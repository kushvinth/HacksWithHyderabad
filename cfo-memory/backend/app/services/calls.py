"""Call and message drafts plus call results (§12.3, §12.4).

Drafts are pending `call` / `reminder` actions with narrator scripts (en / hi). Nothing is dialled
or sent: a result is recorded by the founder after an approved call.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Action, Counterparty, Invoice, Org, PaymentProfile, Promise, utcnow
from app.engine.money import money_str, q2, to_decimal
from app.narrator.templates import call_script, format_date, format_inr
from app.services import collections as coll
from app.services.actions import create_action
from app.services.common import audit, notify

PROMISE_GRACE_DAYS = 3
OUTCOMES = ("promise", "stated_rule", "dispute", "no_answer")
LANGS = ("en", "hi")


def _contact_name(cp: Optional[Counterparty], override: Optional[str]) -> Optional[str]:
    if override:
        return override
    contact = (cp.contact or {}) if cp is not None else {}
    return contact.get("name") if isinstance(contact, dict) else None


def _receivable_preview(session: Session, org: Org, invoice: Invoice) -> dict[str, Any]:
    """Deterministic 'before' view for the approval card (expected date from the engine)."""
    cp = session.get(Counterparty, invoice.counterparty_id)
    row = coll.receivable_view(org, invoice, cp, coll.active_profiles(session, org), coll.open_promises(session, org))
    return {
        "before": {"expected_date": row["expected_date"], "expected_day": row["expected_day"],
                   "risk": row["risk"], "outstanding": row["outstanding"]},
        "after": None,
        "note": "A promise recorded after the call moves the expected date; nothing is sent automatically.",
    }


def _existing_open(session: Session, org: Org, kind: str, invoice_id: str) -> Optional[Action]:
    for act in session.scalars(
        select(Action).where(Action.org_id == org.id, Action.kind == kind,
                             Action.status.in_(("pending", "approved")))
        .order_by(Action.created_at.desc())
    ):
        if (act.payload or {}).get("invoice_id") == invoice_id:
            return act
    return None


def create_call_draft(
    session: Session,
    org: Org,
    invoice: Invoice,
    *,
    actor: str,
    lang: str = "en",
    contact_name: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[Action, bool]:
    """Pending `call` action with en + hi scripts. 409 if the invoice is held (§12.2)."""
    if lang not in LANGS:
        raise AppError("invalid_lang", "lang must be 'en' or 'hi'", status=422)
    cp = coll.assert_chaseable(session, invoice)
    if not idempotency_key:
        existing = _existing_open(session, org, "call", invoice.id)
        if existing is not None:
            return existing, False
    amount = coll.outstanding(invoice)
    who = _contact_name(cp, contact_name)
    cp_name = cp.name if cp else invoice.counterparty_id
    scripts = {
        code: call_script(code, cp_name, invoice.number, amount, invoice.due_date, org.name, who)
        for code in LANGS
    }
    payload = {
        "invoice_id": invoice.id,
        "invoice_number": invoice.number,
        "counterparty_id": invoice.counterparty_id,
        "counterparty_name": cp_name,
        "contact_name": who,
        "amount": money_str(amount),
        "due_date": invoice.due_date.isoformat(),
        "lang": lang,
        "script": scripts[lang],
        "scripts": scripts,
        "channel_mode": "fixture",
    }
    return create_action(
        session, org, "call", f"Call {cp_name} about invoice {invoice.number}", payload,
        actor=actor, preview=_receivable_preview(session, org, invoice),
        idempotency_key=idempotency_key, ref_type="invoice", ref_id=invoice.id,
    )


def reminder_text(lang: str, cp_name: str, invoice_ref: str, amount: Decimal, due: date, company: str,
                  contact: Optional[str]) -> str:
    """Short written reminder built from narrator formatting helpers."""
    who = contact or cp_name
    amt = format_inr(amount)
    when = format_date(due)
    if lang == "hi":
        return (f"Namaste {who} ji, {company} ki taraf se yaad dila rahe hain: invoice {invoice_ref} "
                f"({amt}) {when} ko due hai. Kripya payment date confirm karein. Dhanyavaad.")
    return (f"Hello {who}, a reminder from {company}: invoice {invoice_ref} for {amt} is due on {when}. "
            f"Please confirm the payment date. Thank you.")


def create_message_draft(
    session: Session,
    org: Org,
    invoice: Invoice,
    *,
    actor: str,
    lang: str = "en",
    contact_name: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[Action, bool]:
    """Pending `reminder` action (rendered + logged on approval, never delivered). 409 if held."""
    if lang not in LANGS:
        raise AppError("invalid_lang", "lang must be 'en' or 'hi'", status=422)
    cp = coll.assert_chaseable(session, invoice)
    if not idempotency_key:
        existing = _existing_open(session, org, "reminder", invoice.id)
        if existing is not None:
            return existing, False
    amount = coll.outstanding(invoice)
    who = _contact_name(cp, contact_name)
    cp_name = cp.name if cp else invoice.counterparty_id
    texts = {code: reminder_text(code, cp_name, invoice.number, amount, invoice.due_date, org.name, who)
             for code in LANGS}
    payload = {
        "invoice_id": invoice.id,
        "invoice_number": invoice.number,
        "counterparty_id": invoice.counterparty_id,
        "counterparty_name": cp_name,
        "contact_name": who,
        "amount": money_str(amount),
        "due_date": invoice.due_date.isoformat(),
        "lang": lang,
        "text": texts[lang],
        "texts": texts,
        "channel_mode": "fixture",
    }
    return create_action(
        session, org, "reminder", f"Reminder to {cp_name} for invoice {invoice.number}", payload,
        actor=actor, preview=_receivable_preview(session, org, invoice),
        idempotency_key=idempotency_key, ref_type="invoice", ref_id=invoice.id,
    )


def _parse_date(value: Any, field: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise AppError("invalid_date", f"{field} must be an ISO date", status=422) from None


def _days(value: Any, field: str) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        d = to_decimal(value)
    except (TypeError, ValueError, ArithmeticError):
        raise AppError("invalid_number", f"{field} must be a whole number of days", status=422) from None
    if d < 0:
        raise AppError("invalid_number", f"{field} must be >= 0", status=422)
    return d


def record_call_result(
    session: Session,
    org: Org,
    action: Action,
    *,
    actor: str,
    speaker: str,
    outcome: str,
    promised_date: Any = None,
    amount: Any = None,
    rule: Optional[dict[str, Any]] = None,
    dispute_reason: Optional[str] = None,
    note: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """§12.4: promise -> promises row; stated rule -> pending owner_set profile; dispute -> hold.

    Every result is retained as counterparty_behavior with source:call. 409 unless the call is approved.
    """
    if action.kind != "call":
        raise AppError("not_a_call", "Action is not a call", status=409, details={"kind": action.kind})
    if action.status != "approved":
        raise AppError("action_not_approved", "Call result needs an approved call action", status=409,
                       details={"status": action.status})
    if outcome not in OUTCOMES:
        raise AppError("invalid_outcome", f"outcome must be one of {list(OUTCOMES)}", status=422)
    payload = action.payload or {}
    invoice = session.get(Invoice, payload.get("invoice_id")) if payload.get("invoice_id") else None
    if invoice is None or invoice.org_id != org.id:
        raise AppError("not_found", "Invoice for this call not found", status=404)
    cp = session.get(Counterparty, invoice.counterparty_id)
    cp_name = cp.name if cp else invoice.counterparty_id
    before = coll.receivable_view(org, invoice, cp, coll.active_profiles(session, org),
                                  coll.open_promises(session, org))
    result: dict[str, Any] = {"outcome": outcome, "invoice_id": invoice.id, "note": note}
    memory_text: str

    if outcome == "promise":
        if promised_date is None:
            raise AppError("missing_field", "promised_date is required for a promise", status=422)
        pd = _parse_date(promised_date, "promised_date")
        amt = q2(to_decimal(amount)) if amount is not None else coll.outstanding(invoice)
        promise = Promise(
            org_id=org.id, counterparty_id=invoice.counterparty_id, invoice_id=invoice.id,
            promised_date=pd, amount=amt, source="call",
            expires_on=pd + timedelta(days=PROMISE_GRACE_DAYS), status="open", note=note,
        )
        session.add(promise)
        session.flush()
        result["promise"] = {"id": promise.id, "promised_date": pd.isoformat(),
                             "expires_on": promise.expires_on.isoformat(), "amount": money_str(amt)}
        memory_text = (f"On a call on {format_date(org.business_date)}, {cp_name} promised to pay invoice "
                       f"{invoice.number} ({format_inr(amt)}) by {format_date(pd)}.")
    elif outcome == "stated_rule":
        rule = rule or {}
        statement = (rule.get("statement") or note or "").strip()
        median = _days(rule.get("median_delay_days"), "median_delay_days")
        cond = rule.get("condition_document")
        with_doc = _days(rule.get("delay_with_document"), "delay_with_document")
        without_doc = _days(rule.get("delay_without_document"), "delay_without_document")
        if median is None and not (cond and with_doc is not None and without_doc is not None):
            raise AppError("missing_field", "stated_rule needs median_delay_days or a full document condition",
                           status=422)
        if not statement:
            raise AppError("missing_field", "stated_rule needs a statement", status=422)
        version = int(session.scalar(
            select(func.max(PaymentProfile.version)).where(
                PaymentProfile.org_id == org.id, PaymentProfile.counterparty_id == invoice.counterparty_id)
        ) or 0) + 1
        profile = PaymentProfile(
            org_id=org.id, counterparty_id=invoice.counterparty_id, version=version, status="pending",
            median_delay_days=median if median is not None else without_doc,
            p75_delay_days=None, condition_document=cond or None,
            delay_with_document=with_doc, delay_without_document=without_doc,
            sample=[], source="owner_set", statement=statement, confidence=None,
        )
        session.add(profile)
        session.flush()
        notify(session, org.id, user_id, f"Review stated payment rule for {cp_name}", statement,
               ref_type="payment_profile", ref_id=profile.id)
        result["profile_suggestion"] = {"id": profile.id, "status": "pending", "source": "owner_set",
                                        "statement": statement, "version": version}
        memory_text = f"On a call on {format_date(org.business_date)}, {cp_name} stated their payment rule: {statement}"
    elif outcome == "dispute":
        reason = (dispute_reason or note or "").strip()
        if not reason:
            raise AppError("missing_field", "dispute_reason is required for a dispute", status=422)
        # place_hold retains its own behaviour memory; tag it source:call.
        hold = coll.place_hold(session, org, invoice, actor=actor, speaker=speaker,
                               reason=reason, status="disputed", source="call")
        result["hold"] = hold
        memory_text = ""
    else:  # no_answer: logged, not retained (not a primary behaviour event)
        memory_text = ""

    if memory_text:
        coll.enqueue_behavior(session, org, cp, memory_text, speaker=speaker, source="call",
                              metadata={"invoice_id": invoice.id, "action_id": action.id, "outcome": outcome})

    after = coll.receivable_view(org, invoice, cp, coll.active_profiles(session, org),
                                 coll.open_promises(session, org))
    result["expected_before"] = {"date": before["expected_date"], "day": before["expected_day"]}
    result["expected_after"] = {"date": after["expected_date"], "day": after["expected_day"]}
    action.status = "executed"
    action.executed_at = utcnow()
    action.result = result
    audit(session, org.id, actor, "call.result", "action", action.id,
          f"Call result for invoice {invoice.number}: {outcome}",
          {**result, "channel_mode": "fixture"})
    session.flush()
    return result
