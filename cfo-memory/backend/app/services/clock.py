"""Demo clock (spec §15.3): advance org.business_date, apply scheduled occurrences once in date
order, and run review jobs that fall due on the way (so a Day-30 review never sees a Day-78 payment).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    BankLine,
    CashEvent,
    Counterparty,
    Invoice,
    Member,
    Org,
    Promise,
    ReviewJob,
    ScheduledOccurrence,
    User,
    utcnow,
)
from app.engine.money import q2, to_decimal
from app.services.common import audit
from app.services.outcomes import rederive_profiles, run_due_reviews

MAX_ADVANCE_DAYS = 400
PROMISE_GRACE_DAYS = 3


def _event_for_payment(session: Session, org: Org, payload: dict[str, Any]) -> Optional[CashEvent]:
    if payload.get("event_id"):
        ev = session.get(CashEvent, payload["event_id"])
        if ev is not None and ev.org_id == org.id:
            return ev
    stmt = select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.status.in_(("expected", "on_hold")))
    if payload.get("invoice_number") and not payload.get("invoice_id"):
        inv = _invoice_by_number(session, org, str(payload["invoice_number"]))
        if inv is not None:
            payload = {**payload, "invoice_id": inv.id}
    if payload.get("invoice_id"):
        ev = session.scalar(stmt.where(CashEvent.invoice_id == payload["invoice_id"]))
        if ev is not None:
            return ev
    if payload.get("decision_id"):
        stmt = stmt.where(CashEvent.origin_ref == payload["decision_id"])
    if payload.get("counterparty_id"):
        stmt = stmt.where(CashEvent.counterparty_id == payload["counterparty_id"])
        return session.scalar(stmt.where(CashEvent.amount > 0).order_by(CashEvent.nominal_date))
    if payload.get("decision_id"):
        return session.scalar(stmt.where(CashEvent.amount > 0).order_by(CashEvent.nominal_date))
    return None


def _invoice_by_number(session: Session, org: Org, number: str) -> Optional[Invoice]:
    return session.scalar(select(Invoice).where(Invoice.org_id == org.id, Invoice.number == number))


def _last_balance(session: Session, org: Org) -> Decimal:
    line = session.scalar(select(BankLine).where(BankLine.org_id == org.id, BankLine.balance_after.is_not(None))
                          .order_by(BankLine.date.desc(), BankLine.created_at.desc()))
    if line is not None:
        return q2(line.balance_after)
    from app.services import cash as cash_service

    # Same source as the forecast (bank, else the onboarding 'cash' answer), so the first bank line
    # carries the opening balance forward instead of wiping it.
    opening = cash_service.opening_cash(session, org, required=False)
    return q2(opening.amount) if opening is not None else Decimal("0.00")


def _apply_payment(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    p = occ.payload or {}
    ev = _event_for_payment(session, org, p)
    on = occ.on_date
    amount = None
    if p.get("amount") not in (None, ""):
        amount = q2(to_decimal(str(p["amount"])))
    if ev is not None:
        amount = amount if amount is not None else ev.amount
        if abs(amount) < abs(ev.amount):
            # Part-payment: the remainder stays expected on the same event; nothing is marked landed.
            remainder = abs(ev.amount) - abs(amount)
            ev.amount = q2(remainder if ev.amount > 0 else -remainder)
        else:
            ev.status = "landed"
            ev.landed_date = on
            ev.landed_amount = amount
    if amount is None:
        return {"kind": "payment_received", "occurrence_id": occ.id, "status": "unmatched"}
    invoice_id = p.get("invoice_id") or (ev.invoice_id if ev is not None else None)
    inv = session.get(Invoice, invoice_id) if invoice_id else None
    if inv is None and p.get("invoice_number"):
        inv = _invoice_by_number(session, org, str(p["invoice_number"]))
    profile_changes: list[dict[str, Any]] = []
    if inv is not None and inv.org_id == org.id:
        inv.paid_amount = q2((inv.paid_amount or Decimal("0")) + abs(amount))
        fully_paid = inv.paid_amount >= q2(inv.total or Decimal("0"))
        if fully_paid:
            inv.paid_date = on  # only a fully paid invoice is a 'paid' sample for profiles (§9.2)
        if fully_paid and inv.direction == "AR" and inv.counterparty_id:
            # §9.2: a reconciled receipt re-derives the customer's payment profile (new version, history kept).
            session.flush()
            profile_changes = rederive_profiles(session, org, {inv.counterparty_id}, on)
    balance = q2(_last_balance(session, org) + amount)
    line = BankLine(org_id=org.id, date=on, description=p.get("description") or (ev.label if ev else "Payment"),
                    amount=amount, balance_after=balance, external_id=p.get("external_id") or f"occ-{occ.id}",
                    matched_event_id=ev.id if ev else None)
    session.add(line)
    out = {"kind": "payment_received", "occurrence_id": occ.id, "date": on.isoformat(),
           "event_id": ev.id if ev else None, "invoice_id": inv.id if inv is not None else None,
           "amount": str(amount), "balance_after": str(balance)}
    if profile_changes:
        out["profile_changes"] = profile_changes
    return out


def _apply_invoice_issued(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    """A new invoice (ERP/Tally import in the demo timeline): invoice row + its expected cash event."""
    p = occ.payload or {}
    cp = session.get(Counterparty, p.get("counterparty_id") or "") if p.get("counterparty_id") else None
    if (cp is None or cp.org_id != org.id) and p.get("counterparty_tag"):
        cp = session.scalar(select(Counterparty).where(Counterparty.org_id == org.id,
                                                       Counterparty.tag == p["counterparty_tag"]))
    number = str(p.get("number") or f"OCC-{occ.id}")
    if cp is None or cp.org_id != org.id:
        return {"kind": "invoice_issued", "occurrence_id": occ.id, "status": "unmatched", "number": number}
    existing = _invoice_by_number(session, org, number)
    if existing is not None:
        return {"kind": "invoice_issued", "occurrence_id": occ.id, "invoice_id": existing.id, "status": "exists"}
    direction = str(p.get("direction") or "AR").upper()
    total = q2(to_decimal(str(p.get("total") or "0")))
    issue = date.fromisoformat(str(p.get("issue_date") or occ.on_date.isoformat()))
    due = date.fromisoformat(str(p["due_date"])) if p.get("due_date") else issue + timedelta(days=45)
    inv = Invoice(org_id=org.id, counterparty_id=cp.id, number=number, direction=direction, issue_date=issue,
                  due_date=due, subtotal=total, total=total, documents=dict(p.get("documents") or {}))
    session.add(inv)
    session.flush()
    sign = Decimal("1") if direction == "AR" else Decimal("-1")
    ev = CashEvent(org_id=org.id, label=f"{cp.name} {number}", amount=q2(sign * total), nominal_date=due,
                   category="receivable" if direction == "AR" else "payable", counterparty_id=cp.id,
                   invoice_id=inv.id, status="expected", origin="invoice", origin_ref=number)
    session.add(ev)
    session.flush()
    return {"kind": "invoice_issued", "occurrence_id": occ.id, "invoice_id": inv.id, "event_id": ev.id,
            "number": number, "amount": str(total), "due_date": due.isoformat()}


def _apply_ca_correction(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    """A scripted CA correction (§15 Q5) applied through the normal corrections service."""
    from app.services.memory_service import apply_correction

    p = occ.payload or {}
    role = str(p.get("by_role") or "ca")
    member = session.scalar(select(Member).where(Member.org_id == org.id, Member.role == role,
                                                 Member.status == "active"))
    if member is None:
        return {"kind": "ca_correction", "occurrence_id": occ.id, "status": "skipped", "reason": f"no {role} member"}
    user = session.get(User, member.user_id) if member.user_id else None
    field = str(p.get("field") or "gst_holdback")
    target_type = "gst_holdback" if field == "gst_holdback" else "payment_profile"
    body = {"target_type": target_type, "counterparty_id": p.get("counterparty_id") or p.get("counterparty_tag"),
            "kind": "changed", "new": {field: p.get("new")}, "reason": p.get("reason") or "CA correction"}
    try:
        res = apply_correction(session, org, member, user, body, None)
    except AppError as exc:
        return {"kind": "ca_correction", "occurrence_id": occ.id, "status": "failed", "error": exc.code}
    corr = res.get("correction") or {}
    return {"kind": "ca_correction", "occurrence_id": occ.id, "field": field, "new": p.get("new"),
            "correction_id": corr.get("id") if isinstance(corr, dict) else None}


def _apply_document(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    p = occ.payload or {}
    inv = session.get(Invoice, p.get("invoice_id") or "")
    if inv is None or inv.org_id != org.id:
        return {"kind": "document_received", "occurrence_id": occ.id, "status": "unmatched"}
    docs = dict(inv.documents or {})
    docs[str(p.get("document") or "document")] = True
    inv.documents = docs
    return {"kind": "document_received", "occurrence_id": occ.id, "invoice_id": inv.id, "document": p.get("document")}


def _apply_gstr2b(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    p = occ.payload or {}
    inv = session.get(Invoice, p.get("invoice_id") or "")
    if inv is None or inv.org_id != org.id:
        return {"kind": "gstr2b_result", "occurrence_id": occ.id, "status": "unmatched"}
    inv.gstr2b_status = str(p.get("status") or "matched")
    return {"kind": "gstr2b_result", "occurrence_id": occ.id, "invoice_id": inv.id, "status": inv.gstr2b_status}


def _apply_call_result(session: Session, org: Org, occ: ScheduledOccurrence) -> dict[str, Any]:
    p = occ.payload or {}
    outcome = str(p.get("outcome") or ("promise" if p.get("promised_date") else "note"))
    inv = session.get(Invoice, p.get("invoice_id") or "") if p.get("invoice_id") else None
    cp_id = p.get("counterparty_id") or (inv.counterparty_id if inv is not None else None)
    if outcome == "promise" and p.get("promised_date") and cp_id:
        promised = date.fromisoformat(str(p["promised_date"]))
        prom = Promise(org_id=org.id, counterparty_id=cp_id, invoice_id=inv.id if inv is not None else None,
                       promised_date=promised, source="call", expires_on=promised + timedelta(days=PROMISE_GRACE_DAYS),
                       status="open", note=p.get("note"))
        session.add(prom)
        session.flush()
        return {"kind": "call_result", "occurrence_id": occ.id, "outcome": "promise", "promise_id": prom.id,
                "promised_date": promised.isoformat()}
    if outcome in ("dispute", "hold") and inv is not None and inv.org_id == org.id:
        inv.dispute_status = "on_hold"
        inv.hold_reason = p.get("reason") or "Dispute raised on call"
        for ev in session.scalars(select(CashEvent).where(CashEvent.invoice_id == inv.id, CashEvent.status == "expected")):
            ev.status = "on_hold"
        return {"kind": "call_result", "occurrence_id": occ.id, "outcome": "hold", "invoice_id": inv.id}
    return {"kind": "call_result", "occurrence_id": occ.id, "outcome": outcome, "status": "recorded"}


APPLIERS = {
    "payment_received": _apply_payment,
    "payment": _apply_payment,
    "document_received": _apply_document,
    "gstr2b_result": _apply_gstr2b,
    "call_result": _apply_call_result,
    "invoice_issued": _apply_invoice_issued,
    "ca_correction": _apply_ca_correction,
}


def _sweep_promises(session: Session, org: Org, on: date) -> list[dict[str, Any]]:
    out = []
    for prom in session.scalars(select(Promise).where(Promise.org_id == org.id, Promise.status == "open",
                                                      Promise.expires_on.is_not(None), Promise.expires_on < on)):
        inv = session.get(Invoice, prom.invoice_id) if prom.invoice_id else None
        prom.status = "kept" if inv is not None and inv.paid_date is not None and inv.paid_date <= prom.expires_on else "broken"
        out.append({"kind": "promise_" + prom.status, "promise_id": prom.id})
    return out


def advance(session: Session, org: Org, days: Optional[int] = None, to_day: Optional[int] = None,
            to_date: Optional[date] = None, memory: Any = None, actor: str = "system:clock") -> dict[str, Any]:
    """Move the demo clock forward; apply occurrences and due reviews in date order. Returns what happened."""
    start = org.business_date
    for name, delta in (("to_day", to_day), ("days", days)):
        if delta is not None and not -MAX_ADVANCE_DAYS <= int(delta) <= MAX_ADVANCE_DAYS:
            raise AppError("invalid_input", f"Advance at most {MAX_ADVANCE_DAYS} days at a time", status=422,
                           details={"field": name})
    if to_date is not None:
        target = to_date
    elif to_day is not None:
        target = start + timedelta(days=int(to_day))
    elif days is not None:
        target = start + timedelta(days=int(days))
    else:
        raise AppError("invalid_input", "Give days, to_day or to_date", status=422)
    if target < start:
        raise AppError("invalid_input", "The demo clock only moves forward", status=422)
    if (target - start).days > MAX_ADVANCE_DAYS:
        raise AppError("invalid_input", f"Advance at most {MAX_ADVANCE_DAYS} days at a time", status=422)

    occurrences = list(session.scalars(select(ScheduledOccurrence).where(
        ScheduledOccurrence.org_id == org.id, ScheduledOccurrence.status == "pending",
        ScheduledOccurrence.on_date <= target).order_by(ScheduledOccurrence.on_date, ScheduledOccurrence.created_at)))
    job_dates = set(session.scalars(select(ReviewJob.run_on).where(
        ReviewJob.org_id == org.id, ReviewJob.status.in_(("queued", "retry_wait")), ReviewJob.run_on <= target)))
    dates = sorted({max(o.on_date, start) for o in occurrences} | {max(d, start) for d in job_dates} | {target})

    happened: list[dict[str, Any]] = []
    for d in dates:
        org.business_date = d
        for occ in [o for o in occurrences if max(o.on_date, start) == d]:
            applier = APPLIERS.get(occ.kind)
            if applier is None:
                occ.status = "skipped"
                happened.append({"kind": occ.kind, "occurrence_id": occ.id, "status": "skipped"})
                continue
            result = applier(session, org, occ)
            occ.status = "applied"
            occ.applied_at = utcnow()
            session.flush()
            result.setdefault("date", occ.on_date.isoformat())
            happened.append(result)
            audit(session, org.id, actor, f"clock.{occ.kind}", "scheduled_occurrence", occ.id,
                  f"Applied {occ.kind} for {occ.on_date.isoformat()}", {"payload": occ.payload, "result": result})
        happened.extend(_sweep_promises(session, org, d))
        happened.extend(run_due_reviews(session, org, memory, on=d))
    org.business_date = target
    session.flush()
    audit(session, org.id, actor, "clock.advance", "org", org.id,
          f"Demo clock {start.isoformat()} -> {target.isoformat()}",
          {"from": start, "to": target, "events": len(happened)})
    return {"from": start.isoformat(), "to": target.isoformat(), "days": (target - start).days,
            "business_date": target.isoformat(), "happened": happened}


__all__ = ["advance", "APPLIERS"]
