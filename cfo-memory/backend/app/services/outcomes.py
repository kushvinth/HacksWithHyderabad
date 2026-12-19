"""Outcome attribution (spec §10.5): review jobs compare the frozen expectation with what landed.

Never edits the expectation; appends a ``decision_outcomes`` row, re-derives payment profiles from
reconciled payments, enqueues an ``outcome_postmortem`` memory (append to the decision document),
and notifies the founder.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    BankLine,
    CashEvent,
    Counterparty,
    Decision,
    DecisionExpectation,
    DecisionOutcome,
    Invoice,
    Member,
    Org,
    PaymentProfile,
    ReviewJob,
    utcnow,
)
from app.engine.profiles import PaidInvoice, derive_profile, detect_drift_from_payments
from app.narrator.templates import format_inr
from app.services.common import add_feed, audit, enqueue_memory, jsonable, notify

TOLERANCE_DAYS = 3
LEASE_SECONDS = 300
MAX_ATTEMPTS = 5
RESOLVED = ("held", "broken_late", "broken_early")


def _expectation(session: Session, decision: Decision) -> DecisionExpectation:
    exp = session.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == decision.id))
    if exp is None:
        raise AppError("not_committed", "Decision has no committed expectation to review", status=409)
    return exp


def _as_of(exp: DecisionExpectation) -> date:
    raw = (exp.projected or {}).get("as_of")
    return date.fromisoformat(raw) if raw else exp.created_at.date()


def _assumption_result(session: Session, org: Org, a: dict[str, Any], as_of: date, on: date) -> Optional[dict]:
    """Expected vs actual for assumptions tied to a cash event (collection/payment day)."""
    event_id = a.get("event_id")
    if not event_id:
        return None
    ev = session.get(CashEvent, event_id)
    if ev is None or ev.org_id != org.id:
        return {"key": a.get("key"), "expected": a.get("value"), "actual": None, "variance": None,
                "verdict": "pending", "note": "event not found"}
    try:
        expected = int(Decimal(str(a.get("value"))))
    except Exception:
        return None
    landed = ev.status == "landed" and ev.landed_date is not None and ev.landed_date <= on
    if not landed:
        verdict, actual, variance = "pending", None, None
    else:
        actual = (ev.landed_date - as_of).days
        variance = actual - expected
        verdict = "held" if abs(variance) <= TOLERANCE_DAYS else ("broken_late" if variance > 0 else "broken_early")
    return {
        "key": a.get("key"), "event_id": event_id, "counterparty_id": a.get("counterparty_id") or ev.counterparty_id,
        "label": a.get("label") or ev.label, "unit": "day", "expected": expected, "actual": actual,
        "variance": variance, "verdict": verdict, "source": a.get("source"),
        "landed_date": ev.landed_date.isoformat() if landed else None,
        "landed_amount": str(ev.landed_amount) if landed and ev.landed_amount is not None else None,
        "nominal_day": a.get("nominal_day"),
    }


def _lowest_reconciled(session: Session, org: Org, start: date, end: date) -> Optional[dict[str, Any]]:
    lines = list(session.scalars(select(BankLine).where(
        BankLine.org_id == org.id, BankLine.date >= start, BankLine.date <= end, BankLine.balance_after.is_not(None))
        .order_by(BankLine.date)))
    if not lines:
        return None
    low = min(lines, key=lambda b: (b.balance_after, b.date))
    return {"lowest": str(low.balance_after), "date": low.date.isoformat(), "day": (low.date - start).days}


def _dec_or_none(v: Any) -> Optional[Decimal]:
    return None if v is None else Decimal(str(v))


def _same_derivation(current: PaymentProfile, derived: Any) -> bool:
    """Every derived field the forecast reads: median, p75, condition document, with / without delays."""
    return (
        _dec_or_none(current.median_delay_days) == _dec_or_none(derived.median_delay_days)
        and _dec_or_none(current.p75_delay_days) == _dec_or_none(derived.p75_delay_days)
        and (current.condition_document or None) == (derived.condition_document or None)
        and _dec_or_none(current.delay_with_document) == _dec_or_none(derived.delay_with_document)
        and _dec_or_none(current.delay_without_document) == _dec_or_none(derived.delay_without_document)
    )


def _drift_json(payments: list[PaidInvoice]) -> Optional[dict[str, Any]]:
    """§9.3 drift radar over reconciled payments (last 3 vs previous up-to-6, >= 10 days apart)."""
    d = detect_drift_from_payments(payments)
    if not d.flagged:
        return None
    return {"kind": d.kind, "old_median": d.old_median, "new_median": d.new_median,
            "windows": {"old": list(d.old_window), "new": list(d.new_window)}}


def _newly_flagged(old: Optional[dict[str, Any]], new: Optional[dict[str, Any]]) -> bool:
    if not new:
        return False
    if not old:
        return True
    return (old.get("kind"), old.get("new_median")) != (new.get("kind"), new.get("new_median"))


def _announce_drift(session: Session, org: Org, cp: Optional[Counterparty], profile: PaymentProfile,
                    drift: dict[str, Any], on: date) -> None:
    """Feed item + counterparty_behavior memory for a newly flagged drift (the alert sweep picks up profile.drift)."""
    name = cp.name if cp is not None else profile.counterparty_id
    verb = "slowed" if drift["kind"] == "drift" else "sped up"
    text = (f"{name} has {verb}: the last 3 payments came a median {drift['new_median']} days after the due date, "
            f"against {drift['old_median']} before.")
    add_feed(session, org.id, "collections", f"{name} payment behaviour changed", text,
             ref_type="payment_profile", ref_id=profile.id)
    if cp is not None:
        enqueue_memory(
            session, org, "retain_append", f"cp-{cp.tag}-{on.year:04d}-{on.month:02d}", f"Drift radar: {text}",
            "The CFO-Memory agent is speaking (automated drift radar on reconciled payments)", on,
            ["role:founder", "record_kind:counterparty_behavior", f"cp:{cp.tag}", "source:bank_reconciled"],
            {"profile_id": profile.id, "drift": drift},
        )


def rederive_profiles(session: Session, org: Org, counterparty_ids: set[str], on: date) -> list[dict[str, Any]]:
    """§9.2: re-derive profiles from reconciled (paid) AR invoices; new version when it changed."""
    changes: list[dict[str, Any]] = []
    for cp_id in sorted(counterparty_ids):
        invoices = list(session.scalars(select(Invoice).where(
            Invoice.org_id == org.id, Invoice.counterparty_id == cp_id, Invoice.direction == "AR",
            Invoice.paid_date.is_not(None))))
        payments = [PaidInvoice(i.id, i.due_date, i.paid_date, frozenset(k for k, v in (i.documents or {}).items() if v))
                    for i in invoices]
        derived = derive_profile(cp_id, payments)
        if derived is None:
            continue
        current = session.scalar(select(PaymentProfile).where(
            PaymentProfile.org_id == org.id, PaymentProfile.counterparty_id == cp_id, PaymentProfile.status == "active")
            .order_by(PaymentProfile.version.desc()))
        if current is not None and current.source in ("owner_set", "ca_corrected"):
            continue
        drift = _drift_json(payments)
        sample = [{"invoice_id": p.invoice_id, "delay": p.delay} for p in payments]
        confidence = f"{derived.confidence_matching}/{derived.confidence_total}"
        cp = session.get(Counterparty, cp_id)
        if current is not None and _same_derivation(current, derived):
            # Nothing the forecast reads changed: refresh sample / confidence / drift in place (§9.2).
            old_drift = current.drift or None
            current.sample, current.confidence, current.drift = sample, confidence, drift
            session.flush()
            if _newly_flagged(old_drift, drift):
                _announce_drift(session, org, cp, current, drift, on)
            continue
        name = cp.name if cp else cp_id
        statement = f"{name} pays a median {derived.median_delay_days} days after the due date (p75 {derived.p75_delay_days})"
        new = PaymentProfile(
            org_id=org.id, counterparty_id=cp_id, version=(current.version + 1) if current else 1, status="active",
            replaces_id=current.id if current else None, median_delay_days=Decimal(derived.median_delay_days),
            p75_delay_days=Decimal(derived.p75_delay_days), condition_document=derived.condition_document,
            delay_with_document=None if derived.delay_with_document is None else Decimal(derived.delay_with_document),
            delay_without_document=None if derived.delay_without_document is None else Decimal(derived.delay_without_document),
            sample=sample, source="observed", statement=statement, confidence=confidence, drift=drift,
        )
        old_drift = current.drift if current is not None else None
        if current is not None:
            current.status = "replaced"
        session.add(new)
        session.flush()
        if cp is not None:
            # Append, never replace: the monthly cp document also holds call notes, promises and drift
            # radar entries; a 'replace' retain would wipe them (same op as templates.payment_profile_update).
            enqueue_memory(
                session, org, "retain_append", f"cp-{cp.tag}-{on.year:04d}-{on.month:02d}",
                f"Profile update: {statement}. Based on {len(payments)} reconciled payments.",
                "The CFO-Memory agent is speaking (automated payment-profile update)", on,
                ["role:founder", "record_kind:counterparty_behavior", f"cp:{cp.tag}", "source:bank_reconciled"],
                {"profile_id": new.id, "version": new.version},
            )
        if _newly_flagged(old_drift, drift):
            _announce_drift(session, org, cp, new, drift, on)  # appended after the profile update (§9.3)
        changes.append({"counterparty_id": cp_id, "profile_id": new.id, "version": new.version,
                        "median_delay_days": derived.median_delay_days, "drift": drift})
    return changes


def run_review(session: Session, org: Org, decision: Decision, kind: str = "manual", memory: Any = None,
               actor: str = "agent:outcome_reviewer", on: Optional[date] = None) -> DecisionOutcome:
    """§10.5 steps 1-6 for one decision. Appends an outcome; never edits the expectation."""
    exp = _expectation(session, decision)
    on = on or org.business_date
    as_of = _as_of(exp)
    floor = Decimal(str((exp.projected or {}).get("floor") or "0"))

    results = [r for r in (_assumption_result(session, org, a, as_of, on) for a in exp.assumptions or [])
               if r is not None]
    lowest = _lowest_reconciled(session, org, as_of, on)
    actuals = {"review_date": on.isoformat(), "review_day": (on - as_of).days, "events": {
        r["event_id"]: {"landed_date": r["landed_date"], "landed_amount": r["landed_amount"], "actual_day": r["actual"]}
        for r in results if r.get("event_id")}}
    if lowest is not None:
        actuals["lowest_reconciled"] = lowest
        actuals["breached_floor"] = Decimal(lowest["lowest"]) < floor
    variances = {r["key"]: {"expected": r["expected"], "actual": r["actual"], "variance": r["variance"],
                            "unit": r["unit"], "label": r["label"], "counterparty_id": r["counterparty_id"]}
                 for r in results}
    verdict = {r["key"]: r["verdict"] for r in results}
    pending = [r for r in results if r["verdict"] == "pending"]

    lines = []
    for r in results:
        if r["verdict"] == "pending":
            lines.append(f"{r['label']}: expected on Day {r['expected']}, not landed yet.")
        else:
            sign = f"{r['variance']:+d}"
            lines.append(f"{r['label']}: expected Day {r['expected']}, landed Day {r['actual']} ({sign} days) — {r['verdict']}.")
    if lowest is not None:
        lines.append(f"Lowest reconciled balance {format_inr(Decimal(lowest['lowest']))} on {lowest['date']}.")
    summary = " ".join(lines) or "No measurable assumptions were linked to cash events."

    outcome = DecisionOutcome(org_id=org.id, decision_id=decision.id, review_kind=kind, actuals=jsonable(actuals),
                              variances=jsonable(variances), verdict=verdict, summary=summary,
                              source="bank_reconciled")
    session.add(outcome)
    session.flush()

    cp_ids = {r["counterparty_id"] for r in results if r.get("counterparty_id") and r["verdict"] != "pending"}
    profile_changes = rederive_profiles(session, org, cp_ids, on) if cp_ids else []

    resolved = [r for r in results if r["verdict"] in RESOLVED]
    if resolved or kind in ("d90", "manual"):
        cps = [c for c in (session.get(Counterparty, i) for i in {r["counterparty_id"] for r in results if r.get("counterparty_id")}) if c]
        rec = exp.agent_recommendation or "no recommendation"
        chosen = decision.chosen_option_id or (exp.projected or {}).get("option_id")
        held_up = all(r["verdict"] == "held" for r in resolved) if resolved else None
        content = (
            f"Outcome review ({kind}) of decision {decision.id} '{decision.title}' on {on.isoformat()}. {summary} "
            f"The agent had recommended {rec}; the founder chose {chosen}. "
            + ("The expectation held up." if held_up else "The expectation did not hold up." if held_up is False
               else "Evidence is still incomplete.")
        )
        tags = ["role:founder", "record_kind:outcome_postmortem", "source:bank_reconciled"] + [f"cp:{c.tag}" for c in cps]
        enqueue_memory(session, org, "retain_append", decision.id, content,
                       f"The CFO-Memory agent is speaking (automated {kind} outcome attribution)", on, tags,
                       {"decision_id": decision.id, "outcome_id": outcome.id, "record_kind": "outcome_postmortem"})

    if not results or not pending:
        decision.status = "verified"
    else:
        decision.status = "partially_verified"
    title = f"Outcome review ({kind}): {decision.title}"
    body = summary + (" Please confirm the missing evidence." if pending and kind == "d90" else "")
    for m in session.scalars(select(Member).where(Member.org_id == org.id, Member.role == "founder",
                                                  Member.status == "active")):
        notify(session, org.id, m.user_id, title, body, "decision", decision.id)
    add_feed(session, org.id, "decision_lab", title, body, "decision", decision.id)
    audit(session, org.id, actor, "decision.review", "decision", decision.id, title,
          {"outcome_id": outcome.id, "variances": variances, "verdict": verdict, "profile_changes": profile_changes})
    return outcome


def outcome_json(outcome: DecisionOutcome) -> dict[str, Any]:
    return {"id": outcome.id, "decision_id": outcome.decision_id, "review_kind": outcome.review_kind,
            "actuals": outcome.actuals, "variances": outcome.variances, "verdict": outcome.verdict,
            "summary": outcome.summary, "source": outcome.source}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _lease_ok(job: ReviewJob, now: datetime) -> bool:
    if job.status in ("queued", "retry_wait"):
        return True
    if job.status == "leased" and job.lease_until is not None:
        lease = job.lease_until if job.lease_until.tzinfo else job.lease_until.replace(tzinfo=timezone.utc)
        return lease < now
    return False


def run_due_reviews(session: Session, org: Org, memory: Any = None, on: Optional[date] = None) -> list[dict[str, Any]]:
    """Lease and run every review job of org with run_on <= on (default business_date)."""
    on = on or org.business_date
    now = _now()
    jobs = list(session.scalars(select(ReviewJob).where(
        ReviewJob.org_id == org.id, ReviewJob.run_on <= on,
        ReviewJob.status.in_(("queued", "retry_wait", "leased"))).order_by(ReviewJob.run_on, ReviewJob.kind)))
    done: list[dict[str, Any]] = []
    for job in jobs:
        if not _lease_ok(job, now):
            continue
        job.status = "leased"
        job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
        job.attempts += 1
        session.flush()
        decision = session.get(Decision, job.decision_id)
        try:
            if decision is None:
                raise AppError("not_found", "decision missing", status=404)
            with session.begin_nested():
                outcome = run_review(session, org, decision, job.kind, memory, on=job.run_on)
            job.status = "done"
            job.lease_until = None
            done.append({"kind": "review", "job_id": job.id, "decision_id": job.decision_id, "review_kind": job.kind,
                         "run_on": job.run_on.isoformat(), "outcome_id": outcome.id, "status": decision.status,
                         "verdict": outcome.verdict})
        except Exception as exc:  # retry later; dead after MAX_ATTEMPTS
            job.last_error = f"{type(exc).__name__}: {exc}"
            job.status = "dead" if job.attempts >= MAX_ATTEMPTS else "retry_wait"
            job.lease_until = None
            done.append({"kind": "review_failed", "job_id": job.id, "decision_id": job.decision_id,
                         "error": job.last_error})
        session.flush()
    return done


__all__ = ["run_review", "run_due_reviews", "rederive_profiles", "outcome_json"]
