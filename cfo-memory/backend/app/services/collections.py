"""Receivables view (§12.1) and holds (§12.2).

Expected dates come from the engine (app.engine.cash.expected_date, memory mode) using
active payment profiles and open promises; no date maths is reimplemented here.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Action, CashEvent, Counterparty, Invoice, Org, PaymentProfile, Promise
from app.engine.cash import day_of, expected_date
from app.engine.money import ZERO, money_str, q2, round_half_up_int
from app.engine.profiles import pick_profile
from app.engine.types import AppliedProfile, EngineEvent, ProjectionInput
from app.narrator.templates import format_date, format_inr
from app.services.common import audit, enqueue_memory

HELD_STATUSES = ("on_hold", "disputed")
LATE_RISK_DAYS = 7
MESSAGE_WINDOW_DAYS = 7


def _int(value: Any) -> Optional[int]:
    if value is None:
        return None
    return round_half_up_int(Decimal(str(value)))


def invoice_documents(invoice: Invoice) -> frozenset[str]:
    """Documents present on the invoice: JSON may be {'grn_signed': true} or ['po', ...]."""
    docs = invoice.documents or {}
    if isinstance(docs, dict):
        return frozenset(k for k, v in docs.items() if v)
    if isinstance(docs, (list, tuple)):
        return frozenset(str(d) for d in docs)
    return frozenset()


def outstanding(invoice: Invoice) -> Decimal:
    return q2(Decimal(invoice.total or ZERO) - Decimal(invoice.paid_amount or ZERO))


def is_held(invoice: Invoice) -> bool:
    return invoice.dispute_status in HELD_STATUSES


def to_applied(profile: PaymentProfile) -> AppliedProfile:
    return AppliedProfile(
        counterparty_id=profile.counterparty_id,
        median_delay_days=_int(profile.median_delay_days) or 0,
        p75_delay_days=_int(profile.p75_delay_days),
        condition_document=profile.condition_document,
        delay_with_document=_int(profile.delay_with_document),
        delay_without_document=_int(profile.delay_without_document),
        source=profile.source,
        profile_id=profile.id,
    )


def _local_active_profiles(session: Session, org: Org) -> dict[str, tuple[AppliedProfile, PaymentProfile]]:
    rows = session.scalars(
        select(PaymentProfile).where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
        .order_by(PaymentProfile.version.desc())
    )
    by_cp: dict[str, dict[str, PaymentProfile]] = {}
    for row in rows:
        by_cp.setdefault(row.counterparty_id, {}).setdefault(row.source, row)
    out: dict[str, tuple[AppliedProfile, PaymentProfile]] = {}
    for cp_id, sources in by_cp.items():
        applied = {src: to_applied(p) for src, p in sources.items()}
        chosen = pick_profile(applied.get("observed"), applied.get("owner_set"), applied.get("ca_corrected"))
        if chosen is not None:
            out[cp_id] = (chosen, sources[chosen.source])
    return out


def active_profiles(session: Session, org: Org) -> dict[str, tuple[AppliedProfile, PaymentProfile]]:
    """Per counterparty: the effective active profile, shared with the cash forecast when available."""
    try:
        from app.services import cash as cash_service
    except ImportError:
        return _local_active_profiles(session, org)
    rows = cash_service.active_profiles(session, org)
    return {cp_id: (cash_service.to_applied_profile(row), row) for cp_id, row in rows.items()}


def open_promises(session: Session, org: Org) -> dict[str, Promise]:
    """Latest open, unexpired promise per invoice."""
    rows = session.scalars(
        select(Promise).where(Promise.org_id == org.id, Promise.status == "open", Promise.invoice_id.is_not(None))
        .order_by(Promise.created_at.desc(), Promise.id.desc())
    )
    out: dict[str, Promise] = {}
    for p in rows:
        if p.expires_on is not None and p.expires_on < org.business_date:
            continue
        out.setdefault(p.invoice_id, p)
    return out


def _engine_event(invoice: Invoice) -> EngineEvent:
    return EngineEvent(
        event_id=invoice.id,
        label=f"Invoice {invoice.number}",
        amount=outstanding(invoice),
        nominal_date=invoice.due_date,
        category="receivable",
        counterparty_id=invoice.counterparty_id,
        documents=invoice_documents(invoice),
        on_hold=is_held(invoice),
        invoice_id=invoice.id,
    )


def _profile_statement(cp_name: str, profile: AppliedProfile, row: PaymentProfile) -> str:
    if row.statement:
        return row.statement
    if profile.condition_document:
        return (f"{cp_name} pays {profile.delay_with_document or 0} days late with "
                f"{profile.condition_document}, {profile.delay_without_document or 0} days late without it")
    return f"{cp_name} usually pays {profile.median_delay_days} days after the due date"


def receivable_view(
    org: Org,
    invoice: Invoice,
    counterparty: Optional[Counterparty],
    profiles: dict[str, tuple[AppliedProfile, PaymentProfile]],
    promises: dict[str, Promise],
) -> dict[str, Any]:
    """One §12.1 row: expected date (memory mode), risk, reason, next step."""
    as_of = org.business_date
    cp_name = counterparty.name if counterparty else invoice.counterparty_id
    event = _engine_event(invoice)
    promise = promises.get(invoice.id)
    prof = profiles.get(invoice.counterparty_id)
    inp = ProjectionInput(
        as_of=as_of, opening=ZERO, floor=ZERO, events=(event,),
        profiles={invoice.counterparty_id: prof[0]} if prof else {},
        promises={invoice.id: promise.promised_date} if promise else {},
    )
    held = is_held(invoice)
    exp_date, shift = (None, None) if held else expected_date(event, inp, "memory")
    overdue = invoice.due_date < as_of

    if held:
        risk = "on_hold"
    elif overdue:
        risk = "overdue"
    elif exp_date is not None and (exp_date - invoice.due_date).days > LATE_RISK_DAYS:
        risk = "late_risk"
    else:
        risk = "on_time"

    docs = invoice_documents(invoice)
    if held:
        reason = invoice.hold_reason or "On hold"
    elif promise is not None:
        reason = f"{cp_name} promised payment on {format_date(promise.promised_date)}"
    elif prof is not None:
        reason = _profile_statement(cp_name, prof[0], prof[1])
    elif overdue:
        reason = f"Overdue since {format_date(invoice.due_date)}; not enough payment history"
    else:
        reason = "Not enough payment history; expected on the due date"

    do_not_chase = bool(counterparty and counterparty.do_not_chase)
    if held or do_not_chase:
        next_step = "none"
    elif prof is not None and prof[0].condition_document and prof[0].condition_document not in docs:
        next_step = "request_document"
    elif risk in ("overdue", "late_risk"):
        next_step = "call"
    elif (invoice.due_date - as_of).days <= MESSAGE_WINDOW_DAYS:
        next_step = "message"
    else:
        next_step = "none"

    return {
        "invoice_id": invoice.id,
        "number": invoice.number,
        "counterparty_id": invoice.counterparty_id,
        "counterparty_name": cp_name,
        "counterparty_tag": counterparty.tag if counterparty else None,
        "issue_date": invoice.issue_date.isoformat() if invoice.issue_date else None,
        "due_date": invoice.due_date.isoformat(),
        "due_day": day_of(as_of, invoice.due_date),
        "total": money_str(invoice.total),
        "outstanding": money_str(outstanding(invoice)),
        "outstanding_display": format_inr(outstanding(invoice)),
        "expected_date": exp_date.isoformat() if exp_date else None,
        "expected_day": day_of(as_of, exp_date) if exp_date else None,
        "expected_source": (shift.reason if shift else ("nominal" if exp_date else None)),
        "delay_days": shift.delay_days if shift else None,
        "profile_id": prof[1].id if prof else None,
        "profile_source": prof[0].source if prof else None,
        "risk": risk,
        "reason": reason,
        "next_step": next_step,
        "on_hold": held,
        "hold_reason": invoice.hold_reason if held else None,
        "do_not_chase": held or do_not_chase,
        "documents": sorted(docs),
        "promise": (
            {"id": promise.id, "promised_date": promise.promised_date.isoformat(),
             "expires_on": promise.expires_on.isoformat() if promise.expires_on else None,
             "source": promise.source}
            if promise else None
        ),
    }


def list_receivables(session: Session, org: Org, risk: Optional[str] = None) -> list[dict[str, Any]]:
    """Open AR invoices (outstanding > 0) with §12.1 fields, sorted by expected day then due date."""
    invoices = list(session.scalars(
        select(Invoice).where(Invoice.org_id == org.id, Invoice.direction == "AR")
    ))
    invoices = [i for i in invoices if outstanding(i) > ZERO]
    cps = {c.id: c for c in session.scalars(select(Counterparty).where(Counterparty.org_id == org.id))}
    profiles = active_profiles(session, org)
    promises = open_promises(session, org)
    rows = [receivable_view(org, inv, cps.get(inv.counterparty_id), profiles, promises) for inv in invoices]
    if risk:
        rows = [r for r in rows if r["risk"] == risk]
    far = 10 ** 6
    rows.sort(key=lambda r: (r["expected_day"] if r["expected_day"] is not None else -far, r["due_date"], r["number"]))
    return rows


def get_receivable_invoice(session: Session, org: Org, invoice_id: str) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None or invoice.org_id != org.id or invoice.direction != "AR":
        raise AppError("not_found", "Receivable invoice not found", status=404)
    return invoice


def assert_chaseable(session: Session, invoice: Invoice) -> Counterparty:
    """409 invoice_on_hold / do_not_chase: no outbound action may target a held invoice (§12.2)."""
    if is_held(invoice):
        raise AppError("invoice_on_hold", "Invoice is on hold; no outbound action can target it",
                       status=409, details={"invoice_id": invoice.id, "hold_reason": invoice.hold_reason})
    cp = session.get(Counterparty, invoice.counterparty_id)
    if cp is not None and cp.do_not_chase:
        raise AppError("do_not_chase", "Counterparty is marked do-not-chase", status=409,
                       details={"counterparty_id": cp.id})
    if outstanding(invoice) <= ZERO:
        raise AppError("invoice_paid", "Invoice has nothing outstanding", status=409,
                       details={"invoice_id": invoice.id})
    return cp  # type: ignore[return-value]


def behavior_document_id(counterparty: Optional[Counterparty], on: date, fallback: str) -> str:
    tag = counterparty.tag if counterparty else fallback
    return f"cp-{tag}-{on.year:04d}-{on.month:02d}"


def enqueue_behavior(
    session: Session,
    org: Org,
    counterparty: Optional[Counterparty],
    content: str,
    *,
    speaker: str,
    source: str,
    extra_tags: Iterable[str] = (),
    metadata: Optional[dict[str, Any]] = None,
) -> None:
    """Retain a counterparty_behavior memory (role:founder) via the outbox (§11.4)."""
    tags = ["role:founder", "record_kind:counterparty_behavior", f"source:{source}"]
    if counterparty is not None:
        tags.append(f"cp:{counterparty.tag}")
    tags.extend(extra_tags)
    enqueue_memory(
        session, org, "retain_append",
        behavior_document_id(counterparty, org.business_date, counterparty.id if counterparty else "unknown"),
        content,
        f"{speaker} speaking (collections, business date {org.business_date.isoformat()})",
        org.business_date,
        tags,
        metadata,
    )


def _expire_pending_chases(session: Session, org: Org, invoice: Invoice, actor: str) -> list[str]:
    """Pending or approved-but-not-executed outbound actions for a newly held invoice can no longer go out."""
    expired: list[str] = []
    for act in session.scalars(
        select(Action).where(Action.org_id == org.id, Action.status.in_(("pending", "approved")),
                             Action.kind.in_(("call", "reminder", "counter_offer", "gst_holdback_notice")))
    ):
        if (act.payload or {}).get("invoice_id") == invoice.id:
            act.status = "expired"
            act.reason = "invoice placed on hold"
            expired.append(act.id)
            audit(session, org.id, actor, "action.expired", "action", act.id,
                  "Expired: invoice placed on hold", {"invoice_id": invoice.id})
    return expired


def place_hold(
    session: Session,
    org: Org,
    invoice: Invoice,
    *,
    actor: str,
    speaker: str,
    reason: str,
    status: str = "on_hold",
    source: str = "founder",
) -> dict[str, Any]:
    """Hold an invoice and its cash events (§12.2); audited and retained."""
    if status not in HELD_STATUSES:
        raise AppError("invalid_status", "hold status must be on_hold or disputed", status=422)
    before = invoice.dispute_status
    invoice.dispute_status = status
    invoice.hold_reason = reason
    if status == "disputed":
        invoice.disputed = True
        invoice.dispute_reason = reason
    events = list(session.scalars(
        select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.invoice_id == invoice.id,
                                CashEvent.status == "expected")
    ))
    for ev in events:
        ev.status = "on_hold"
    expired = _expire_pending_chases(session, org, invoice, actor)
    cp = session.get(Counterparty, invoice.counterparty_id)
    audit(session, org.id, actor, "receivable.hold", "invoice", invoice.id,
          f"Placed invoice {invoice.number} on hold: {reason}",
          {"before": before, "after": status, "reason": reason, "events": [e.id for e in events],
           "expired_actions": expired, "do_not_chase": True})
    cp_name = cp.name if cp else invoice.counterparty_id
    enqueue_behavior(
        session, org, cp,
        f"Invoice {invoice.number} from {cp_name} ({format_inr(outstanding(invoice))}) was put on hold "
        f"on {format_date(org.business_date)}: {reason}.",
        speaker=speaker, source=source,
        metadata={"invoice_id": invoice.id, "event": "hold"},
    )
    session.flush()
    return {"invoice_id": invoice.id, "status": status, "hold_reason": reason,
            "events_held": [e.id for e in events], "expired_actions": expired}


def release_hold(
    session: Session, org: Org, invoice: Invoice, *, actor: str, speaker: str, reason: Optional[str] = None
) -> dict[str, Any]:
    """Release a hold: invoice and its held cash events go back to expected; audited and retained."""
    if not is_held(invoice):
        raise AppError("not_on_hold", "Invoice is not on hold", status=409, details={"invoice_id": invoice.id})
    before = invoice.dispute_status
    old_reason = invoice.hold_reason
    invoice.dispute_status = "none"
    invoice.hold_reason = None
    invoice.disputed = False
    events = list(session.scalars(
        select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.invoice_id == invoice.id,
                                CashEvent.status == "on_hold")
    ))
    for ev in events:
        ev.status = "expected"
    cp = session.get(Counterparty, invoice.counterparty_id)
    audit(session, org.id, actor, "receivable.release", "invoice", invoice.id,
          f"Released hold on invoice {invoice.number}",
          {"before": before, "after": "none", "previous_reason": old_reason, "reason": reason,
           "events": [e.id for e in events]})
    cp_name = cp.name if cp else invoice.counterparty_id
    enqueue_behavior(
        session, org, cp,
        f"Hold on invoice {invoice.number} from {cp_name} was released on {format_date(org.business_date)}"
        + (f": {reason}." if reason else "."),
        speaker=speaker, source="founder",
        metadata={"invoice_id": invoice.id, "event": "release"},
    )
    session.flush()
    return {"invoice_id": invoice.id, "status": "none", "events_released": [e.id for e in events]}
