"""Decision loop (spec §10): criteria-first drafts, evaluation, commit approval and freezing.

Flow: ``create_draft`` -> ``update_draft`` (fill criteria) -> ``evaluate`` -> ``request_commit``
(creates a pending ``commit_decision`` action) -> the founder approves it through the generic
action decide endpoint, which calls ``ACTION_HANDLERS['commit_decision']`` = ``approve_commit``
(also exposed as ``on_action_approved``). All numbers come from ``app.engine``; this module only
gathers inputs from the database and stores results.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable, Optional

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    Action,
    BankLine,
    CashEvent,
    Counterparty,
    DeepReview,
    Decision,
    DecisionExpectation,
    DecisionOutcome,
    Encumbrance,
    Invoice,
    Member,
    Org,
    PaymentProfile,
    Promise,
    ReviewJob,
    make_decision_id,
    utcnow,
)
from app.engine import scenarios as S
from app.engine.buffer import floor_amount
from app.engine.cash import project
from app.engine.errors import EngineError
from app.engine.money import ZERO, q2, to_decimal
from app.engine.statutory.msme_payables import applicability, regime_from_config, statutory_due_date
from app.engine.types import (
    AppliedProfile,
    EngineEvent,
    OptionResult,
    OptionSpec,
    Projection,
    ProjectionInput,
    StatutoryPayable,
)
from app.memory.port import MemoryUnavailable
from app.narrator.templates import format_inr
from app.services.action_registry import register
from app.services.common import add_feed, audit, business_day, enqueue_memory, jsonable, load_config, memory_status

CATEGORIES = ("credit_order", "purchase", "capex", "hire", "debt", "discount", "supplier_stretch", "early_pay")
EDITABLE_STATUSES = ("draft", "evaluating", "awaiting_approval")
FROZEN_STATUSES = ("committed", "review_due", "verified", "partially_verified", "superseded")
REVIEW_KINDS = (("d30", 30), ("d60", 60), ("d90", 90))
RECALL_TYPES = ["world", "experience", "observation"]
RECALL_TIMEOUT_S = 2.0
FOUNDER_ROLES = ("founder",)

CRITERIA_QUESTIONS: dict[str, str] = {
    "thesis": "Why do you want to do this? (one or two sentences)",
    "assumptions": "What numbers are you assuming? e.g. expected collection day, margin, ramp-up.",
    "alternatives": "Which alternatives did you consider?",
    "urgency_context": "Why now? What happens if you wait?",
    "floor": "Which cash floor should this decision respect?",
}

INPUT_QUESTIONS: dict[str, dict[str, str]] = {
    "credit_order": {"customer_id": "Which customer placed the order?", "amount": "What is the order amount?"},
    "purchase": {"amount": "How much is the purchase?"},
    "capex": {"amount": "How much is the capital purchase?"},
    "hire": {"annual_ctc": "What is the annual CTC per person?"},
    "discount": {"event_id": "Which receivable would get the early-pay offer?", "discount": "What discount %?",
                 "pay_by": "By which date would they pay?"},
    "supplier_stretch": {"event_id": "Which bill do you want to stretch?", "defer_to": "Defer it to which date?"},
    "early_pay": {"event_id": "Which bill offers the early-pay discount?", "discount": "What discount?",
                  "discount_days": "Discount window (days)?", "net_days": "Net terms (days)?"},
    "debt": {"options": "Describe the loan options (custom options with their events)."},
}


# ---------------------------------------------------------------- immutability guard (§20)


@event.listens_for(DecisionExpectation, "before_update")
def _expectation_is_immutable(mapper: Any, connection: Any, target: DecisionExpectation) -> None:
    raise ValueError("decision_expectations are immutable once committed")


@event.listens_for(DecisionExpectation, "before_delete")
def _expectation_no_delete(mapper: Any, connection: Any, target: DecisionExpectation) -> None:
    raise ValueError("decision_expectations cannot be deleted")


@event.listens_for(DecisionOutcome, "before_update")
def _outcome_is_append_only(mapper: Any, connection: Any, target: DecisionOutcome) -> None:
    raise ValueError("decision_outcomes are append-only")


# ---------------------------------------------------------------- helpers


def _engine_error(exc: EngineError) -> AppError:
    return AppError(exc.code, exc.message, status=exc.status, details=exc.details)


def _dec(value: Any, field: str) -> Decimal:
    """Decimal from user input; floats are rejected (money is never float)."""
    try:
        return to_decimal(value)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise AppError("invalid_input", f"{field} must be a decimal string or integer", status=422,
                       details={"field": field}) from exc


def _date(value: Any, field: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise AppError("invalid_input", f"{field} must be an ISO date", status=422, details={"field": field}) from exc


def _clean_number(value: Any) -> Any:
    """Assumption values: keep ints/strings; floats become decimal strings."""
    if isinstance(value, float):
        return str(Decimal(str(value)))
    if isinstance(value, Decimal):
        return str(value)
    return value


def org_floor(org: Org) -> Decimal:
    return floor_amount(org.floor_days, org.fixed_monthly_outflow)


def get_decision(session: Session, org: Org, decision_id: str) -> Decision:
    decision = session.get(Decision, decision_id)
    if decision is None or decision.org_id != org.id:
        raise AppError("not_found", "Decision not found", status=404)
    _sync_awaiting(session, org, decision)
    return decision


def _sync_awaiting(session: Session, org: Org, decision: Decision) -> None:
    """A decision awaiting approval falls back to 'evaluating' once no commit approval is still open
    (the generic decide endpoint has no reject hook, so this reconciles lazily on read)."""
    if decision.status != "awaiting_approval":
        return
    open_action = session.scalar(select(Action).where(
        Action.org_id == org.id, Action.kind == "commit_decision", Action.ref_id == decision.id,
        Action.status.in_(("pending", "approved", "executed"))).limit(1))
    if open_action is None:
        decision.status = "evaluating"
        session.flush()


def on_action_rejected(session: Session, org: Org, action: Action, member: Optional[Member] = None,
                       memory: Any = None) -> Optional[dict]:
    """Call when a commit_decision approval is rejected/expired: the decision goes back to 'evaluating'."""
    if action.kind != "commit_decision" or action.org_id != org.id:
        return None
    decision = session.get(Decision, (action.payload or {}).get("decision_id", ""))
    if decision is None or decision.org_id != org.id:
        return None
    _sync_awaiting(session, org, decision)
    return {"decision_id": decision.id, "status": decision.status}


def _counterparty(session: Session, org: Org, cp_id: Optional[str]) -> Optional[Counterparty]:
    if not cp_id:
        return None
    cp = session.get(Counterparty, cp_id)
    if cp is None or cp.org_id != org.id:
        cp = session.scalar(select(Counterparty).where(Counterparty.org_id == org.id, Counterparty.tag == cp_id))
    return cp


# ---------------------------------------------------------------- projection input (§7.1)


def opening_cash(session: Session, org: Org) -> Decimal:
    """Reconciled cash at the start of Day 0: last bank balance on or before business_date."""
    line = session.scalar(
        select(BankLine)
        .where(BankLine.org_id == org.id, BankLine.date <= org.business_date, BankLine.balance_after.is_not(None))
        .order_by(BankLine.date.desc(), BankLine.created_at.desc())
    )
    if line is not None:
        return q2(line.balance_after)
    profile = org.profile or {}
    for key in ("opening_cash", "cash_today", "opening_balance", "cash"):
        if profile.get(key) is not None:
            return q2(to_decimal(str(profile[key])))
    return ZERO


def active_profiles(session: Session, org: Org) -> dict[str, AppliedProfile]:
    rows = session.scalars(
        select(PaymentProfile).where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
        .order_by(PaymentProfile.version)
    )
    out: dict[str, AppliedProfile] = {}
    for p in rows:
        if p.median_delay_days is None:
            continue

        def _i(x: Any) -> Optional[int]:
            return None if x is None else int(Decimal(str(x)).to_integral_value())

        out[p.counterparty_id] = AppliedProfile(
            counterparty_id=p.counterparty_id, median_delay_days=_i(p.median_delay_days) or 0,
            p75_delay_days=_i(p.p75_delay_days), condition_document=p.condition_document,
            delay_with_document=_i(p.delay_with_document), delay_without_document=_i(p.delay_without_document),
            source=p.source, profile_id=p.id,
        )
    return out


def _invoice_documents(session: Session, invoice_id: Optional[str]) -> frozenset[str]:
    if not invoice_id:
        return frozenset()
    inv = session.get(Invoice, invoice_id)
    if inv is None:
        return frozenset()
    return frozenset(k for k, v in (inv.documents or {}).items() if v)


def _own_projection_input(session: Session, org: Org, horizon_days: int = 91) -> ProjectionInput:
    events: list[EngineEvent] = []
    rows = session.scalars(
        select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.status.in_(("expected", "on_hold")))
        .order_by(CashEvent.nominal_date, CashEvent.id)
    )
    for ev in rows:
        events.append(EngineEvent(
            event_id=ev.id, label=ev.label, amount=ev.amount, nominal_date=ev.nominal_date,
            category=ev.category, protected=ev.protected, discretionary=ev.discretionary,
            counterparty_id=ev.counterparty_id,
            documents=_invoice_documents(session, ev.invoice_id) | frozenset(ev.documents or ()),
            on_hold=ev.status == "on_hold", invoice_id=ev.invoice_id,
        ))
    promises: dict[str, date] = {}
    for p in session.scalars(select(Promise).where(Promise.org_id == org.id, Promise.status == "open")):
        if p.expires_on is not None and p.expires_on < org.business_date:
            continue
        if p.invoice_id:
            promises[p.invoice_id] = p.promised_date
    return ProjectionInput(
        as_of=org.business_date, opening=opening_cash(session, org), floor=org_floor(org),
        horizon_days=horizon_days, events=tuple(events), profiles=active_profiles(session, org),
        promises=promises,
    )


def projection_input(session: Session, org: Org, horizon_days: int = 91) -> ProjectionInput:
    """Use the cash lane's builder when it exists, else the local one (same §7.1 rules)."""
    try:
        from app.services import cash as cash_service  # type: ignore[attr-defined]
    except Exception:
        cash_service = None
    builder = getattr(cash_service, "build_projection_input", None) if cash_service else None
    if callable(builder):
        try:
            inp = builder(session, org, horizon_days=horizon_days)
            if isinstance(inp, ProjectionInput):
                return inp
        except TypeError:
            pass
    return _own_projection_input(session, org, horizon_days)


# ---------------------------------------------------------------- drafts (§10.1)


def missing_info(org: Org, decision: Decision) -> list[dict[str, str]]:
    """Criteria (and category inputs) still needed before evaluation; empty when ready."""
    criteria = decision.criteria or {}
    missing: list[dict[str, str]] = []
    if not str(criteria.get("thesis") or "").strip():
        missing.append({"field": "thesis", "question": CRITERIA_QUESTIONS["thesis"]})
    assumptions = criteria.get("assumptions") or []
    if not any(isinstance(a, dict) and a.get("key") and a.get("value") not in (None, "") for a in assumptions):
        missing.append({"field": "assumptions", "question": CRITERIA_QUESTIONS["assumptions"]})
    if not criteria.get("alternatives"):
        missing.append({"field": "alternatives", "question": CRITERIA_QUESTIONS["alternatives"]})
    if not str(criteria.get("urgency_context") or "").strip():
        missing.append({"field": "urgency_context", "question": CRITERIA_QUESTIONS["urgency_context"]})
    if criteria.get("floor") in (None, ""):
        missing.append({"field": "floor", "question": CRITERIA_QUESTIONS["floor"]})
    inputs = decision.inputs or {}
    if not inputs.get("options"):
        for field, question in INPUT_QUESTIONS.get(decision.category, {}).items():
            if inputs.get(field) in (None, "", []):
                missing.append({"field": f"inputs.{field}", "question": question})
    return missing


def _normalise_criteria(org: Org, criteria: dict[str, Any]) -> dict[str, Any]:
    out = dict(criteria or {})
    if "assumptions" in out:
        cleaned = []
        for a in out.get("assumptions") or []:
            if not isinstance(a, dict):
                continue
            item = {k: _clean_number(v) for k, v in a.items()}
            item.setdefault("source", "founder")
            cleaned.append(item)
        out["assumptions"] = cleaned
    if isinstance(out.get("alternatives"), str):
        out["alternatives"] = [out["alternatives"]]
    if out.get("floor") in (None, ""):
        out["floor"] = str(org_floor(org))
        out.setdefault("floor_source", f"org floor: {org.floor_days} days of fixed outflow")
    else:
        out["floor"] = str(q2(_dec(out["floor"], "criteria.floor")))
    return out


def _normalise_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    def clean(v: Any) -> Any:
        if isinstance(v, float):
            raise AppError("invalid_input", "numbers must be strings or integers, never floats", status=422)
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list):
            return [clean(x) for x in v]
        return v

    return clean(dict(inputs or {}))


def evaluation_for(evaluation: Optional[dict[str, Any]], member: Optional[Member]) -> Optional[dict[str, Any]]:
    """A stored evaluation as this member may see it: a CA never gets founder-lens memory citations (§13.1)."""
    if not evaluation or member is None or member.role != "ca" or evaluation.get("lens") == "ca":
        return evaluation
    out = dict(evaluation)
    out["options"] = [
        {**o, "citations": [c for c in (o.get("citations") or []) if c.get("source") != "hindsight"]}
        for o in evaluation.get("options") or []
    ]
    out["lens_note"] = "Memory citations from the founder's evaluation are hidden in the CA lens; re-evaluate to see yours."
    return out


def serialize_decision(session: Session, org: Org, decision: Decision, full: bool = False,
                       member: Optional[Member] = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": decision.id, "category": decision.category, "title": decision.title, "status": decision.status,
        "stakes_level": decision.stakes_level, "counterparty_id": decision.counterparty_id,
        "inputs": decision.inputs, "criteria": decision.criteria, "chosen_option_id": decision.chosen_option_id,
        "committed_by": decision.committed_by,
        "committed_at": decision.committed_at.isoformat() if decision.committed_at else None,
        "created_at": decision.created_at.isoformat() if decision.created_at else None,
        "missing_info": missing_info(org, decision) if decision.status in EDITABLE_STATUSES else [],
        "recommended_option_id": (decision.evaluation or {}).get("recommended_option_id"),
    }
    if full:
        body["evaluation"] = evaluation_for(decision.evaluation, member)
        exp = session.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == decision.id))
        body["expectation"] = None if exp is None else {
            "thesis": exp.thesis, "assumptions": exp.assumptions, "alternatives_rejected": exp.alternatives_rejected,
            "urgency_context": exp.urgency_context, "projected": exp.projected,
            "agent_recommendation": exp.agent_recommendation, "review_dates": exp.review_dates,
            "frozen_at": exp.created_at.isoformat() if exp.created_at else None,
        }
        outcomes = session.scalars(
            select(DecisionOutcome).where(DecisionOutcome.decision_id == decision.id)
            .order_by(DecisionOutcome.created_at, DecisionOutcome.id)
        )
        body["outcomes"] = [
            {"id": o.id, "review_kind": o.review_kind, "actuals": o.actuals, "variances": o.variances,
             "verdict": o.verdict, "summary": o.summary, "source": o.source,
             "created_at": o.created_at.isoformat() if o.created_at else None}
            for o in outcomes
        ]
        jobs = session.scalars(select(ReviewJob).where(ReviewJob.decision_id == decision.id).order_by(ReviewJob.run_on))
        body["review_jobs"] = [
            {"id": j.id, "kind": j.kind, "run_on": j.run_on.isoformat(), "day": business_day(org, j.run_on),
             "status": j.status} for j in jobs
        ]
        reviews = session.scalars(select(DeepReview).where(DeepReview.decision_id == decision.id))
        body["deep_reviews"] = [{"id": r.id, "level": r.level, "status": r.status} for r in reviews]
    return body


def create_draft(session: Session, org: Org, member: Member, payload: dict[str, Any]) -> Decision:
    """POST /decisions: a draft with category + inputs; criteria are captured before options (§10.1)."""
    category = str(payload.get("category") or "")
    if category not in CATEGORIES:
        raise AppError("invalid_category", f"category must be one of {', '.join(CATEGORIES)}", status=422)
    title = str(payload.get("title") or "").strip() or category.replace("_", " ").title()
    inputs = _normalise_inputs(payload.get("inputs") or {})
    cp_id = payload.get("counterparty_id") or inputs.get("customer_id") or inputs.get("counterparty_id")
    cp = _counterparty(session, org, cp_id)
    base_id = make_decision_id(org.business_date, payload.get("slug") or title)
    decision_id, n = base_id, 2
    while session.get(Decision, decision_id) is not None:
        decision_id, n = f"{base_id}-{n}", n + 1
    decision = Decision(
        id=decision_id, org_id=org.id, category=category, title=title, status="draft",
        counterparty_id=cp.id if cp else None, inputs=inputs,
        criteria=_normalise_criteria(org, payload.get("criteria") or {}), created_by=member.user_id,
    )
    session.add(decision)
    session.flush()
    audit(session, org.id, member.user_id, "decision.create", "decision", decision.id,
          f"Draft decision '{title}' ({category})", {"inputs": inputs})
    return decision


def _cancel_pending_commits(session: Session, org: Org, decision: Decision) -> None:
    """Inputs changed while a commit was awaiting approval: that approval is now stale."""
    for a in session.scalars(select(Action).where(
            Action.org_id == org.id, Action.kind == "commit_decision", Action.ref_id == decision.id,
            Action.status == "pending")):
        a.status = "expired"


def update_draft(session: Session, org: Org, member: Member, decision: Decision, patch: dict[str, Any]) -> Decision:
    """PATCH /decisions/{id}: merge criteria/inputs. Committed decisions are frozen (409)."""
    if decision.status not in EDITABLE_STATUSES:
        raise AppError("decision_frozen", "A committed decision can't be edited; its expectation is immutable",
                       status=409, details={"status": decision.status})
    old = {"title": decision.title, "inputs": decision.inputs, "criteria": decision.criteria}
    if patch.get("title"):
        decision.title = str(patch["title"]).strip()
    if patch.get("inputs") is not None:
        decision.inputs = {**(decision.inputs or {}), **_normalise_inputs(patch["inputs"])}
        cp = _counterparty(session, org, decision.inputs.get("customer_id") or decision.inputs.get("counterparty_id"))
        if cp is not None:
            decision.counterparty_id = cp.id
    if patch.get("criteria") is not None:
        merged = {**(decision.criteria or {}), **dict(patch["criteria"])}
        decision.criteria = _normalise_criteria(org, merged)
    if decision.status == "awaiting_approval":
        _cancel_pending_commits(session, org, decision)
    if decision.status in ("evaluating", "awaiting_approval"):
        decision.status = "draft"  # inputs changed: the old evaluation is stale
        decision.evaluation = None
    session.flush()
    audit(session, org.id, member.user_id, "decision.update", "decision", decision.id,
          f"Updated draft '{decision.title}'", {"old": old, "patch": patch})
    return decision


# ---------------------------------------------------------------- options (§10.2)


def _cost_events(session: Session, org: Org, decision: Decision, costs: Iterable[dict[str, Any]],
                 ) -> tuple[tuple[EngineEvent, ...], tuple[StatutoryPayable, ...], list[str]]:
    """Supplier costs of an order -> outflow events (+ MSE statutory payables per §8.2)."""
    events: list[EngineEvent] = []
    payables: list[StatutoryPayable] = []
    cp_ids: list[str] = []
    booked_payables: Optional[dict[str, StatutoryPayable]] = None
    for i, c in enumerate(costs):
        booked = _booked_event(session, org, c.get("event_id"))
        if booked is not None:
            # A supplier cost already booked (e.g. the imported AP invoice): reuse the real event so the
            # order's options include it and decline removes it; never double-count it.
            from app.services.cash import to_engine_event

            inv = session.get(Invoice, booked.invoice_id) if booked.invoice_id else None
            events.append(to_engine_event(booked, inv))
            if booked_payables is None:
                booked_payables = {p.event_id: p for p, *_ in _mse_payable_rows(session, org)}
            if booked.id in booked_payables:
                payables.append(booked_payables[booked.id])
            if booked.counterparty_id:
                cp_ids.append(booked.counterparty_id)
            continue
        amount = q2(_dec(c.get("amount"), f"inputs.costs[{i}].amount"))
        amount = abs(amount)
        supplier = _counterparty(session, org, c.get("supplier_id") or c.get("counterparty_id"))
        name = supplier.name if supplier else str(c.get("label") or "Supplier")
        acceptance = (_date(c["acceptance_date"], "acceptance_date") if c.get("acceptance_date")
                      else org.business_date + timedelta(days=int(c.get("acceptance_day", 0))))
        status = applicability(supplier.mse_category, supplier.activity) if supplier else "unverified"
        if c.get("due_date"):
            due = _date(c["due_date"], "due_date")
        elif status in ("applies", "unverified") and supplier is not None:
            due = statutory_due_date(acceptance, supplier.written_agreement_days)
        else:
            due = acceptance + timedelta(days=int(c.get("terms_days", 30)))
        event_id = f"{decision.id}-cost-{i + 1}"
        statutory = supplier is not None and status in ("applies", "unverified")
        label = str(c.get("label") or (f"{name} (MSE due)" if statutory else name))
        events.append(EngineEvent(
            event_id=event_id, label=label, amount=-amount, nominal_date=due, category="payable",
            protected=bool(c.get("protected", statutory)), counterparty_id=supplier.id if supplier else None,
        ))
        if supplier is not None:
            cp_ids.append(supplier.id)
            if statutory:
                payables.append(StatutoryPayable(
                    event_id=event_id, supplier_id=supplier.id, supplier_name=supplier.name, amount=amount,
                    due_date=due, status=status, gst_amount=q2(_dec(c.get("gst_amount", 0), "gst_amount")),
                    itc_claimed=bool(c.get("itc_claimed", True)),
                ))
    return tuple(events), tuple(payables), cp_ids


def _booked_event(session: Session, org: Org, event_id: Any) -> Optional[CashEvent]:
    if not event_id:
        return None
    ev = session.get(CashEvent, str(event_id))
    if ev is None or ev.org_id != org.id or ev.status not in ("expected", "on_hold"):
        return None
    return ev


def booked_cost_ids(session: Session, org: Org, decision: Decision) -> set[str]:
    """Ids of already-booked cash events that this decision's inputs.costs claim as order costs."""
    out: set[str] = set()
    for c in (decision.inputs or {}).get("costs") or []:
        ev = _booked_event(session, org, c.get("event_id")) if isinstance(c, dict) else None
        if ev is not None:
            out.add(ev.id)
    return out


def order_baseline(session: Session, org: Org, decision: Decision, inp: ProjectionInput) -> ProjectionInput:
    """The org projection without the booked costs the order owns (options add them back)."""
    ids = booked_cost_ids(session, org, decision)
    if not ids:
        return inp
    return replace(inp, events=tuple(e for e in inp.events if e.event_id not in ids))


def _mse_payable_rows(session: Session, org: Org) -> list[Any]:
    try:
        from app.services.statutory import mse_payables
    except ImportError:  # pragma: no cover - statutory lane missing
        return []
    return mse_payables(session, org)


def _booked_mse_payables(session: Session, org: Org, skip: set[str]) -> tuple[tuple[StatutoryPayable, ...], list[str]]:
    """Open MSE supplier payables already booked as cash events (e.g. imported AP invoices).

    They are in the baseline projection, so an option that pushes cash negative on their 43B(h) due day
    must show the year-end exposure even when the order's own costs were not passed as inputs.
    """
    out: list[StatutoryPayable] = []
    ids: list[str] = []
    for payable, cp, _inv, _event in _mse_payable_rows(session, org):
        if payable.event_id in skip:
            continue
        out.append(payable)
        if cp.id not in ids:
            ids.append(cp.id)
    return tuple(out), ids


def _custom_options(decision: Decision) -> tuple[OptionSpec, ...]:
    specs = []
    for i, o in enumerate((decision.inputs or {}).get("options") or []):
        add = tuple(
            EngineEvent(
                event_id=e.get("event_id") or f"{decision.id}-opt{i + 1}-ev{j + 1}", label=e.get("label", "Event"),
                amount=_dec(e.get("amount"), "options.add.amount"), nominal_date=_date(e.get("date") or e.get("nominal_date"), "date"),
                category=e.get("category", "other"), protected=bool(e.get("protected", False)),
                discretionary=bool(e.get("discretionary", False)), counterparty_id=e.get("counterparty_id"),
            )
            for j, e in enumerate(o.get("add") or [])
        )
        specs.append(OptionSpec(
            option_id=f"{decision.id}:{o.get('option_id') or f'custom_{i + 1}'}", label=o.get("label") or f"Option {i + 1}",
            kind=o.get("kind") or "custom", add=add, remove=tuple(o.get("remove") or ()),
        ))
    return tuple(specs)


def build_options(session: Session, org: Org, decision: Decision, inp: ProjectionInput, stakes_level: int,
                  ) -> tuple[tuple[OptionSpec, ...], dict[str, str], list[str]]:
    """Category option builders (engine) -> (specs, names, counterparty ids involved)."""
    inputs = decision.inputs or {}
    names = {cp.id: cp.name for cp in session.scalars(select(Counterparty).where(Counterparty.org_id == org.id))}
    cp_ids: list[str] = [decision.counterparty_id] if decision.counterparty_id else []
    custom = _custom_options(decision)
    try:
        if decision.category == "credit_order":
            customer = _counterparty(session, org, inputs.get("customer_id"))
            if customer is None:
                raise AppError("invalid_input", "inputs.customer_id must be a counterparty of this org", status=422)
            if customer.id not in cp_ids:
                cp_ids.append(customer.id)
            amount = _dec(inputs.get("amount"), "inputs.amount")
            if inputs.get("nominal_date"):
                nominal = _date(inputs["nominal_date"], "inputs.nominal_date")
            else:
                nominal = org.business_date + timedelta(days=int(inputs.get("terms_days", 45)))
            costs, payables, supplier_ids = _cost_events(session, org, decision, inputs.get("costs") or [])
            booked, booked_ids = _booked_mse_payables(session, org, {p.event_id for p in payables})
            payables = payables + booked
            supplier_ids = supplier_ids + [s for s in booked_ids if s not in supplier_ids]
            cp_ids.extend(s for s in supplier_ids if s not in cp_ids)
            specs = S.credit_order_options(
                inp, order_id=decision.id, customer_id=customer.id, customer_name=customer.name, amount=amount,
                nominal_date=nominal, costs=costs, statutory=payables, stakes_level=stakes_level,
                advance_pct=inputs.get("advance_pct"),
                discount_apr=inputs.get("discount_apr", org.credit_line_apr if inputs.get("offer_discounting") else None),
                shorter_terms_days=inputs.get("shorter_terms_days"), documents=inputs.get("documents") or (),
            )
        elif decision.category in ("purchase", "capex"):
            order_date = _date(inputs["order_date"], "inputs.order_date") if inputs.get("order_date") else org.business_date
            specs = S.purchase_options(
                inp, purchase_id=decision.id, label=decision.title, amount=abs(_dec(inputs.get("amount"), "inputs.amount")),
                order_date=order_date, supplier_id=inputs.get("supplier_id"), protected=bool(inputs.get("protected", False)),
            )
        elif decision.category == "hire":
            first = _date(inputs["first_payday"], "first_payday") if inputs.get("first_payday") else None
            specs = S.hire_options(
                inp, annual_ctc=_dec(inputs.get("annual_ctc"), "inputs.annual_ctc"),
                proposed_basic_da=_dec(inputs.get("proposed_basic_da", 0), "inputs.proposed_basic_da"),
                headcount=int(inputs.get("headcount", 1)), first_payday=first,
            )
        elif decision.category == "discount":
            specs = S.discount_options(inp, event_id=str(inputs.get("event_id")),
                                       discount=_dec(inputs.get("discount"), "inputs.discount"),
                                       pay_by=_date(inputs.get("pay_by"), "inputs.pay_by"))
        elif decision.category == "supplier_stretch":
            specs = S.supplier_stretch_options(inp, event_id=str(inputs.get("event_id")),
                                               defer_to=_date(inputs.get("defer_to"), "inputs.defer_to"))
        elif decision.category == "early_pay":
            specs = S.early_pay_options(
                inp, event_id=str(inputs.get("event_id")), discount=_dec(inputs.get("discount"), "inputs.discount"),
                discount_days=int(inputs.get("discount_days")), net_days=int(inputs.get("net_days")),
                credit_apr=org.credit_line_apr if org.credit_line_apr is not None else _dec(inputs.get("credit_apr"), "credit_apr"),
                credit_headroom=org.credit_line_limit,
            )
        elif decision.category == "debt":
            if not custom:
                raise AppError("not_implemented", "Debt option builder is not implemented; pass custom options",
                               status=501, details={"feature": "debt_option_builder"})
            specs = ()
        else:  # pragma: no cover - guarded by CATEGORIES
            specs = ()
    except EngineError as exc:
        raise _engine_error(exc) from exc
    all_specs = tuple(specs) + custom
    # §8.2 runs for every category: an option that deepens the trough under a booked MSE bill shows
    # the year-end exposure (and escalates to Level 3) just like an order does. Order options already
    # carry them from credit_order_options; custom options (any category) get them here.
    first_open = len(specs) if decision.category == "credit_order" else 0
    booked_all, _ = _booked_mse_payables(session, org, set())
    if booked_all:
        all_specs = tuple(
            spec if i < first_open else replace(spec, statutory=tuple(spec.statutory) + tuple(
                p for p in booked_all if p.event_id not in {x.event_id for x in spec.statutory}))
            for i, spec in enumerate(all_specs)
        )
    for spec in all_specs:
        for ev in spec.add:
            if ev.counterparty_id and ev.counterparty_id not in cp_ids:
                cp_ids.append(ev.counterparty_id)
    return all_specs, names, cp_ids


def public_option_id(decision_id: str, result_kind: str, option_id: str, meta: dict[str, Any]) -> str:
    """Stable, short option ids for the API: accept_as_is, advance_35, discounting, decline ..."""
    suffix = option_id.split(":", 1)[1] if option_id.startswith(decision_id + ":") else option_id
    if result_kind == "accept_as_is":
        return "accept_as_is"
    if result_kind == "accept_with_advance" and meta.get("advance_pct") is not None:
        pct = (Decimal(str(meta["advance_pct"])) * 100).normalize()
        return f"advance_{pct:f}".replace(".", "_")
    return suffix


# ---------------------------------------------------------------- stakes router (§10.6)


def unencumbered_cash(session: Session, org: Org, opening: Decimal) -> Decimal:
    enc = sum((e.amount for e in session.scalars(select(Encumbrance).where(Encumbrance.org_id == org.id))), ZERO)
    return q2(opening - enc)


def stakes_level(session: Session, org: Org, decision: Decision, inp: ProjectionInput,
                 statutory_exposure: bool = False) -> tuple[int, list[str]]:
    """Level 3 triggers (§10.6), else Level 2 for material decisions, else Level 1."""
    inputs = decision.inputs or {}
    reasons: list[str] = []
    amount = Decimal("0")
    if inputs.get("amount") not in (None, ""):
        amount = abs(_dec(inputs.get("amount"), "inputs.amount"))
    if decision.category == "credit_order":
        free = unencumbered_cash(session, org, inp.opening)
        if amount > free * Decimal("0.5"):
            reasons.append("credit exposure above 50% of unencumbered cash")
    if decision.category == "debt":
        revenue = (org.profile or {}).get("annual_revenue")
        if revenue not in (None, "") and amount > to_decimal(str(revenue)) * Decimal("0.15"):
            reasons.append("new debt above 15% of annual revenue")
    if decision.category == "hire" and int(inputs.get("headcount", 1)) >= 3:
        reasons.append("hiring 3 or more people")
    if statutory_exposure:
        reasons.append("statutory year-end exposure")
    if reasons:
        return 3, reasons
    monthly = org.fixed_monthly_outflow or ZERO
    if decision.category in ("capex", "debt", "hire") or (monthly > 0 and amount >= monthly * Decimal("0.25")):
        return 2, ["material decision"]
    return 1, []


# ---------------------------------------------------------------- citations and déjà vu (§10.7, §11.6)


def _records_citations(session: Session, org: Org, cp: Counterparty) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    prof = session.scalar(select(PaymentProfile).where(
        PaymentProfile.org_id == org.id, PaymentProfile.counterparty_id == cp.id, PaymentProfile.status == "active"))
    if prof is not None:
        text = prof.statement or f"{cp.name} pays a median {prof.median_delay_days} days after the due date"
        out.append({"source": "records", "label": "from records", "counterparty_id": cp.id, "text": text,
                    "profile_id": prof.id, "sample": prof.sample})
    for d in session.scalars(select(Decision).where(Decision.org_id == org.id, Decision.counterparty_id == cp.id,
                                                    Decision.status.in_(("verified", "partially_verified")))):
        last = session.scalar(select(DecisionOutcome).where(DecisionOutcome.decision_id == d.id)
                              .order_by(DecisionOutcome.created_at.desc()))
        out.append({"source": "records", "label": "from records", "counterparty_id": cp.id,
                    "decision_id": d.id, "text": (last.summary if last else d.title)})
    return out


def gather_citations(session: Session, org: Org, cps: list[Counterparty], query: str, memory: Any,
                     member: Optional[Member] = None) -> tuple[list[dict[str, Any]], bool]:
    """Hindsight recall per counterparty through the member's lens (founder: cp tag any_strict; CA: cp tag +
    role:ca all_strict, §13.1), 2 s; records fallback. Returns (citations, degraded)."""
    from app.services.memory_service import lens_for, recall_filter

    citations: list[dict[str, Any]] = []
    degraded = False
    bank = org.memory_bank_id or f"msme:{org.id}"
    lens = lens_for(member)
    for cp in cps:
        hits = None
        if memory is not None:
            try:
                tags, match = recall_filter([cp.tag], lens)
                hits = memory.recall(bank, f"{cp.name} {query}", tags=tags, tags_match=match,
                                     types=RECALL_TYPES, max_tokens=2048, timeout=RECALL_TIMEOUT_S)
            except (MemoryUnavailable, TimeoutError, Exception):
                hits, degraded = None, True
        if hits:
            for h in hits[:3]:
                citations.append({"source": "hindsight", "memory_id": h.id, "text": h.text, "type": h.type,
                                  "occurred": h.occurred_start, "document_id": h.document_id,
                                  "counterparty_id": cp.id})
        else:
            citations.extend(_records_citations(session, org, cp))
        if cp.kind == "supplier" and cp.mse_category not in (None, "non_mse"):
            citations.append(_kb_citation(org, cp, memory))
    return citations, degraded


def _kb_citation(org: Org, cp: Counterparty, memory: Any) -> dict[str, Any]:
    kb = org.knowledge_bank_id or f"kb:{org.id}"
    try:
        hits = memory.kb_search(kb, f"Udyam {cp.name}", timeout=RECALL_TIMEOUT_S) if memory is not None else []
    except Exception:
        hits = []
    if hits:
        h = hits[0]
        return {"source": "kb", "document": h.title, "document_id": h.document_id, "passage": h.text[:280],
                "counterparty_id": cp.id, "verified": True}
    return {"source": "kb", "document": None, "passage": "Contract unverified — check the uploaded PDF",
            "counterparty_id": cp.id, "verified": False}


def past_decisions(session: Session, org: Org, exclude_id: Optional[str] = None) -> list[S.PastDecision]:
    """Verified decisions as déjà-vu candidates (§10.7)."""
    out: list[S.PastDecision] = []
    for d in session.scalars(select(Decision).where(Decision.org_id == org.id, Decision.status == "verified")):
        if d.id == exclude_id:
            continue
        outcomes = list(session.scalars(select(DecisionOutcome).where(DecisionOutcome.decision_id == d.id)
                                        .order_by(DecisionOutcome.created_at)))
        broke = any(str(v).startswith("broken") for o in outcomes for v in (o.verdict or {}).values())
        breached = any((o.actuals or {}).get("breached_floor") for o in outcomes)
        cps = {d.counterparty_id} if d.counterparty_id else set()
        exp = session.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == d.id))
        for a in (exp.assumptions if exp else []) or []:
            if isinstance(a, dict) and a.get("counterparty_id"):
                cps.add(a["counterparty_id"])
        out.append(S.PastDecision(
            decision_id=d.id, title=d.title, month=d.id[len("decision-"):len("decision-") + 7] if d.id.startswith("decision-") else "",
            status=d.status, broke_assumption=broke, breached_floor=bool(breached), counterparty_ids=frozenset(cps),
            outcome_summary=outcomes[-1].summary if outcomes and outcomes[-1].summary else "",
            citations=(d.id,),
        ))
    return out


# ---------------------------------------------------------------- evaluation (§10.3)


def _projection_json(p: Projection) -> dict[str, Any]:
    return {
        "lowest": str(p.lowest), "lowest_day": p.lowest_day, "first_breach_day": p.first_breach_day,
        "first_negative_day": p.first_negative_day, "days_under_floor": p.days_under_floor,
        "closing": str(p.series[-1].closing) if p.series else str(p.opening),
        "protected_at_risk": [{"event_id": r.event_id, "label": r.label, "day": r.day, "amount": str(r.amount)}
                              for r in p.protected_at_risk],
        "shifted": [{"event_id": s.event_id, "label": s.label, "amount": str(s.amount), "counterparty_id": s.counterparty_id,
                     "nominal_day": s.nominal_day, "expected_day": s.expected_day, "reason": s.reason,
                     "delay_days": s.delay_days, "profile_id": s.profile_id} for s in p.shifted],
        "series": [format(q2(pt.closing), "f") for pt in p.series],
    }


def _event_json(e: EngineEvent) -> dict[str, Any]:
    return {"event_id": e.event_id, "label": e.label, "amount": str(e.amount), "nominal_date": e.nominal_date.isoformat(),
            "category": e.category, "protected": e.protected, "discretionary": e.discretionary,
            "counterparty_id": e.counterparty_id, "documents": sorted(e.documents), "invoice_id": e.invoice_id}


def recommend_option(results: list[OptionResult]) -> Optional[OptionResult]:
    """§10.3: best safe option, else best tight option (by lowest), else the decline/defer fallback.

    Only an order's literal "decline" is held back as the fallback (the §19 Q4 exception: a safe
    decline never hides a workable way to say yes, so advance_35 is recommended). Every other kind,
    including wait / dont / pay_net / pay_full / defer, competes on the normal rule, so a safe
    "wait" beats a tight "split" exactly as engine.recommend does."""
    candidates = [r for r in results if r.kind not in ORDER_FALLBACK_KINDS]
    for verdict in ("safe", "tight"):
        pool = [r for r in candidates if r.verdict == verdict]
        if pool:
            return max(pool, key=lambda r: (r.memory.lowest, -results.index(r)))
    return next((r for r in results if r.kind in S.DECLINE_KINDS), None)


ORDER_FALLBACK_KINDS = frozenset({"decline"})


def _run_engine(session: Session, org: Org, decision: Decision, inp: ProjectionInput, level: int):
    specs, names, cp_ids = build_options(session, org, decision, inp, level)
    if not specs:
        raise AppError("no_options", "No options could be built for this decision", status=422)
    regime = None
    if org.tax_regime in ("sec115baa", "legacy"):
        cfg = load_config(session, f"tax.{org.tax_regime}", org.business_date, org.id)
        regime = regime_from_config(org.tax_regime, cfg if isinstance(cfg, dict) else None)
    try:
        ev = S.evaluate_options(inp, specs, regime=regime, past_decisions=past_decisions(session, org, decision.id),
                                names=names)
    except EngineError as exc:
        raise _engine_error(exc) from exc
    return specs, names, cp_ids, ev


def evaluate(session: Session, org: Org, member: Member, decision: Decision, memory: Any) -> dict[str, Any]:
    """POST /decisions/{id}/evaluate: Level 1 result (engine + statutory + recall + KB), stakes level."""
    if decision.status not in EDITABLE_STATUSES:
        raise AppError("decision_frozen", "Decision is already committed", status=409)
    missing = missing_info(org, decision)
    if missing:
        raise AppError("missing_info", "Answer these before options are shown", status=422,
                       details={"missing_info": missing})
    inp = order_baseline(session, org, decision, projection_input(session, org))
    floor_in_force = (decision.criteria or {}).get("floor")
    if floor_in_force not in (None, ""):
        # §10.1: the floor captured on the decision is the one evaluated (and later frozen and reviewed).
        inp = replace(inp, floor=q2(_dec(floor_in_force, "criteria.floor")))
    level, level_reasons = stakes_level(session, org, decision, inp)
    specs, names, cp_ids, ev = _run_engine(session, org, decision, inp, level)
    if level < 3 and any(r.statutory for r in ev.options):
        level, level_reasons = stakes_level(session, org, decision, inp, statutory_exposure=True)
        specs, names, cp_ids, ev = _run_engine(session, org, decision, inp, level)

    rbi = load_config(session, "rbi_bank_rate", org.business_date, org.id)
    interest_pa = (Decimal(str(rbi)) * 3).normalize()
    cps = [c for c in (session.get(Counterparty, i) for i in cp_ids) if c is not None]
    citations, degraded = gather_citations(session, org, cps, decision.title, memory, member)
    cite_by_cp: dict[str, list[dict[str, Any]]] = {}
    for c in citations:
        cite_by_cp.setdefault(c.get("counterparty_id") or "", []).append(c)

    baseline = project(inp, "memory")
    rec = recommend_option(list(ev.options))
    spec_by_id = {s.option_id: s for s in specs}
    options_json = []
    for r in ev.options:
        pid = public_option_id(decision.id, r.kind, r.option_id, dict(r.meta))
        spec = spec_by_id[r.option_id]
        involved = {e.counterparty_id for e in spec.add if e.counterparty_id}
        involved |= {s.counterparty_id for s in r.memory.shifted if s.counterparty_id}
        opt_cites = [c for cp_id in involved for c in cite_by_cp.get(cp_id, [])]
        options_json.append({
            "option_id": pid, "engine_option_id": r.option_id, "label": r.label, "kind": r.kind,
            "verdict": r.verdict, "reason": r.reason, "reasons": list(r.reasons),
            "books": _projection_json(r.books), "memory": _projection_json(r.memory),
            "statutory": [{
                "rule": "sec37_2g", "kind": x.kind, "event_id": x.event_id, "supplier": x.supplier_name,
                "due": x.due_date.isoformat(), "due_day": x.due_day, "payable_day": x.payable_day,
                "disallowed": str(x.disallowed), "rate": str(x.effective_rate), "tax_hit": str(x.tax_hit),
                "interest_rate_pa": str(interest_pa), "verified": x.verified,
            } for x in r.statutory],
            "citations": opt_cites,
            "deja_vu": [{"decision_id": m.decision_id, "title": m.title, "month": m.month,
                         "summary": m.outcome_summary, "citations": list(m.citations)} for m in r.deja_vu],
            "meta": jsonable(dict(r.meta)),
            "events": {"add": [_event_json(e) for e in spec.add], "remove": list(spec.remove)},
        })
    rec_id = None
    if rec is not None:
        rec_id = next(o["option_id"] for o in options_json if o["engine_option_id"] == rec.option_id)
    deep = None
    if level >= 2:
        deep_row = session.scalar(select(DeepReview).where(DeepReview.decision_id == decision.id,
                                                           DeepReview.level == level,
                                                           DeepReview.status.in_(("queued", "running"))))
        if deep_row is None:
            deep_row = DeepReview(org_id=org.id, decision_id=decision.id, level=level, status="queued")
            session.add(deep_row)
            session.flush()
        deep = {"id": deep_row.id, "status": deep_row.status, "level": level}
    result = {
        "decision_id": decision.id, "as_of": org.business_date.isoformat(), "stakes_level": level,
        "stakes_reasons": level_reasons, "floor": str(inp.floor), "opening": str(inp.opening),
        "baseline": {"lowest": str(baseline.lowest), "lowest_day": baseline.lowest_day},
        "options": options_json, "recommended_option_id": rec_id,
        "fault_line": None if ev.fault_line is None else {
            "min_advance_pct_no_statutory_risk": None if ev.fault_line.no_statutory_risk_pct is None
            else str(ev.fault_line.no_statutory_risk_pct),
            "min_advance_pct_safe": None if ev.fault_line.safe_pct is None else str(ev.fault_line.safe_pct),
        },
        "deep_review": deep,
        "citations_source": "records" if degraded else "hindsight",
        "lens": "ca" if member is not None and member.role == "ca" else "founder",
    }
    decision.evaluation = jsonable(result)
    decision.stakes_level = level
    if decision.status == "awaiting_approval":
        _cancel_pending_commits(session, org, decision)
    decision.status = "evaluating"
    session.flush()
    add_feed(session, org.id, "decision_lab", f"Evaluated: {decision.title}",
             f"{len(options_json)} options checked against the cash floor; recommended {rec_id}",
             ref_type="decision", ref_id=decision.id)
    audit(session, org.id, member.user_id, "decision.evaluate", "decision", decision.id,
          f"Evaluated '{decision.title}': recommended {rec_id}",
          {"inputs": {"opening": inp.opening, "floor": inp.floor, "as_of": inp.as_of, "events": len(inp.events)},
           "outputs": {o["option_id"]: {"verdict": o["verdict"], "lowest": o["memory"]["lowest"]} for o in options_json},
           "fault_line": result["fault_line"]})
    result["memory_status"] = "degraded" if degraded else memory_status(session, org, memory)
    return result


def find_option(decision: Decision, option_id: str) -> dict[str, Any]:
    for o in (decision.evaluation or {}).get("options", []):
        if option_id in (o.get("option_id"), o.get("engine_option_id")):
            return o
    raise AppError("unknown_option", f"Option {option_id} is not in the latest evaluation", status=422)


# ---------------------------------------------------------------- commit (§10.4)


def request_commit(session: Session, org: Org, member: Member, decision: Decision,
                   option_id: Optional[str] = None) -> Action:
    """POST /decisions/{id}/commit: creates (or returns) the pending commit_decision approval."""
    if decision.status in FROZEN_STATUSES:
        raise AppError("decision_frozen", "Decision is already committed", status=409)
    if not decision.evaluation:
        raise AppError("not_evaluated", "Evaluate the decision before committing", status=409)
    option_id = option_id or decision.evaluation.get("recommended_option_id")
    if not option_id:
        raise AppError("invalid_input", "option_id is required", status=422)
    opt = find_option(decision, option_id)
    key = f"commit:{decision.id}:{opt['option_id']}"
    existing = session.scalar(select(Action).where(Action.org_id == org.id, Action.idempotency_key == key))
    if existing is not None and existing.status in ("pending", "approved", "executed"):
        if existing.status == "pending" and decision.status != "awaiting_approval":
            decision.status = "awaiting_approval"
            session.flush()
        return existing
    if existing is not None or session.scalar(select(Action.id).where(Action.idempotency_key == key)) is not None:
        key = f"{key}:{utcnow().timestamp():.0f}"
    action = Action(
        org_id=org.id, kind="commit_decision", title=f"Commit: {decision.title} — {opt['label']}",
        payload={"decision_id": decision.id, "option_id": opt["option_id"]},
        preview={"before": decision.evaluation.get("baseline"),
                 "after": {"lowest": opt["memory"]["lowest"], "lowest_day": opt["memory"]["lowest_day"],
                           "first_breach_day": opt["memory"]["first_breach_day"]},
                 "verdict": opt["verdict"], "reason": opt["reason"]},
        status="pending", idempotency_key=key, ref_type="decision", ref_id=decision.id, created_by=member.user_id,
    )
    session.add(action)
    decision.status = "awaiting_approval"
    session.flush()
    add_feed(session, org.id, "decision_lab", f"Commit requested: {decision.title}",
             f"{opt['label']} awaits founder approval", ref_type="decision", ref_id=decision.id)
    audit(session, org.id, member.user_id, "decision.commit_requested", "action", action.id,
          f"Commit of '{decision.title}' ({opt['option_id']}) awaits founder approval",
          {"decision_id": decision.id, "option_id": opt["option_id"]})
    return action


def _derived_assumptions(org: Org, decision: Decision, opt: dict[str, Any], cash_ids: dict[str, str]) -> list[dict]:
    """Founder assumptions + engine expectations for each counterparty inflow the option adds."""
    as_of = org.business_date
    criteria_assumptions = [dict(a) for a in (decision.criteria or {}).get("assumptions") or []]
    shifted = {s["event_id"]: s for s in opt["memory"].get("shifted", [])}
    inflows = [e for e in opt["events"]["add"] if Decimal(e["amount"]) > 0 and e.get("counterparty_id")]
    main = max(inflows, key=lambda e: Decimal(e["amount"])) if inflows else None
    for a in criteria_assumptions:
        key = str(a.get("key", ""))
        if main is not None and "collection" in key and not a.get("event_id"):
            a["event_id"] = cash_ids.get(main["event_id"], main["event_id"])
            a["counterparty_id"] = main["counterparty_id"]
            a.setdefault("unit", "day")
    out = list(criteria_assumptions)
    for e in inflows:
        nominal_day = (date.fromisoformat(e["nominal_date"]) - as_of).days
        s = shifted.get(e["event_id"])
        out.append({
            "key": f"engine.collection_day.{e['event_id']}", "value": s["expected_day"] if s else nominal_day,
            "unit": "day", "source": "engine_memory" if s else "engine_books", "event_id": cash_ids.get(e["event_id"]),
            "counterparty_id": e["counterparty_id"], "nominal_day": nominal_day, "amount": e["amount"],
            "label": e["label"],
        })
    return out


def approve_commit(session: Session, org: Org, action: Action, member: Optional[Member], memory: Any = None,
                   ) -> dict[str, Any]:
    """Founder approval of commit_decision: freeze expectation, create cash events, 3 review jobs, thesis memory."""
    if action.kind != "commit_decision":
        raise AppError("invalid_action", "Not a commit_decision action", status=422)
    if member is None or member.role not in FOUNDER_ROLES:
        raise AppError("forbidden", "Only the founder can approve a decision commit", status=403)
    if action.status in ("rejected", "expired", "failed"):
        raise AppError("action_closed", f"Action is {action.status}", status=409)
    decision = get_decision(session, org, action.payload.get("decision_id", ""))
    if decision.status in FROZEN_STATUSES:
        return dict(action.result or {"decision_id": decision.id, "status": decision.status})
    opt = find_option(decision, action.payload.get("option_id", ""))
    as_of = org.business_date

    # 1-2. real cash events from the chosen option; removed events are cancelled
    cash_ids: dict[str, str] = {}
    booked = booked_cost_ids(session, org, decision)
    for e in opt["events"]["add"]:
        if e["event_id"] in booked:  # already a real cash event: keep it, do not duplicate
            cash_ids[e["event_id"]] = e["event_id"]
            continue
        ce = CashEvent(
            org_id=org.id, label=e["label"], amount=to_decimal(e["amount"]), nominal_date=date.fromisoformat(e["nominal_date"]),
            category=e["category"] if e["category"] in ("receivable", "payable", "payroll", "tax", "loan", "rent",
                                                         "recurring", "purchase") else "other",
            protected=bool(e["protected"]), discretionary=bool(e["discretionary"]), counterparty_id=e["counterparty_id"],
            status="expected", origin="decision", origin_ref=decision.id,
            invoice_id=e.get("invoice_id") or None,
            documents=sorted(e.get("documents") or []) or None,  # evaluated with these documents (§9.2)
        )
        session.add(ce)
        session.flush()
        cash_ids[e["event_id"]] = ce.id
    dropped = booked - {e["event_id"] for e in opt["events"]["add"]}
    for removed in list(opt["events"]["remove"]) + sorted(dropped):
        ce = session.get(CashEvent, removed)
        if ce is not None and ce.org_id == org.id and ce.status == "expected":
            ce.status = "cancelled"

    evaluation = decision.evaluation or {}
    rec_id = evaluation.get("recommended_option_id")
    rec = next((o for o in evaluation.get("options", []) if o["option_id"] == rec_id), None)
    review_dates = [{"kind": k, "run_on": (as_of + timedelta(days=n)).isoformat(), "day": n} for k, n in REVIEW_KINDS]
    criteria = decision.criteria or {}
    alternatives = [o["option_id"] for o in evaluation.get("options", []) if o["option_id"] != opt["option_id"]]
    exp = DecisionExpectation(
        org_id=org.id, decision_id=decision.id, thesis=str(criteria.get("thesis", "")),
        assumptions=jsonable(_derived_assumptions(org, decision, opt, cash_ids)),
        alternatives_rejected=jsonable({"considered": criteria.get("alternatives") or [], "options": alternatives}),
        urgency_context=criteria.get("urgency_context"),
        projected=jsonable({
            "as_of": as_of, "option_id": opt["option_id"], "verdict": opt["verdict"], "floor": criteria.get("floor"),
            "lowest": opt["memory"]["lowest"], "trough_day": opt["memory"]["lowest_day"],
            "breach_day": opt["memory"]["first_breach_day"], "days_under_floor": opt["memory"]["days_under_floor"],
            "statutory_exposure": opt["statutory"], "books_lowest": opt["books"]["lowest"],
            "cash_event_ids": cash_ids,
        }),
        agent_recommendation=(f"{rec_id}: {rec['reason']}" if rec else None),
        review_dates=review_dates,
    )
    session.add(exp)
    # 3. review jobs on Days 30/60/90 (business dates)
    for kind, n in REVIEW_KINDS:
        session.add(ReviewJob(org_id=org.id, decision_id=decision.id, kind=kind, run_on=as_of + timedelta(days=n),
                              status="queued", idempotency_key=f"review:{decision.id}:{kind}"))
    decision.status = "committed"
    decision.chosen_option_id = opt["option_id"]
    decision.committed_by = member.user_id
    decision.committed_at = utcnow()
    add_feed(session, org.id, "decision_lab", f"Committed: {decision.title}",
             f"{opt['label']} approved; expectation locked and reviews scheduled", ref_type="decision",
             ref_id=decision.id)

    # 4. decision_thesis memory (outbox, same transaction)
    cp_tags = sorted({c.tag for c in (session.get(Counterparty, i) for i in
                                       {e["counterparty_id"] for e in opt["events"]["add"] if e["counterparty_id"]}
                                       | ({decision.counterparty_id} if decision.counterparty_id else set()))
                      if c is not None})
    founder_name = member.display_name or "the founder"
    assumptions_txt = "; ".join(f"{a.get('key')} = {a.get('value')} {a.get('unit') or ''}".strip()
                                for a in criteria.get("assumptions") or [])
    content = (
        f"Decision {decision.id} committed on {as_of.isoformat()}: {decision.title}. "
        f"Chosen option: {opt['label']} ({opt['option_id']}), verdict {opt['verdict']}. "
        f"Thesis: {criteria.get('thesis', '')}. Assumptions: {assumptions_txt or 'none stated'}. "
        f"Alternatives considered: {', '.join(map(str, criteria.get('alternatives') or [])) or 'none'}; "
        f"options rejected: {', '.join(alternatives) or 'none'}. Urgency: {criteria.get('urgency_context', '')}. "
        f"Projected lowest {format_inr(Decimal(opt['memory']['lowest']))} on Day {opt['memory']['lowest_day']} "
        f"against a floor of {format_inr(Decimal(str(criteria.get('floor') or '0')))}. "
        f"The agent recommended {rec_id or 'no option'}."
    )
    tags = ["role:founder", "record_kind:decision_thesis", "source:founder"] + [f"cp:{t}" for t in cp_tags]
    enqueue_memory(session, org, "retain", decision.id, content,
                   f"Founder {founder_name} speaking (decision committed)", as_of, tags,
                   {"decision_id": decision.id, "option_id": opt["option_id"], "record_kind": "decision_thesis"})

    now = utcnow()
    result = {"decision_id": decision.id, "status": "committed", "option_id": opt["option_id"],
              "cash_event_ids": list(cash_ids.values()), "review_dates": review_dates}
    action.status = "executed"
    action.decided_by = action.decided_by or member.user_id
    action.decided_at = action.decided_at or now
    action.executed_at = now
    action.result = jsonable(result)
    session.flush()
    audit(session, org.id, member.user_id, "decision.commit", "decision", decision.id,
          f"Committed '{decision.title}' with {opt['option_id']}",
          {"action_id": action.id, "projected": exp.projected, "cash_event_ids": cash_ids})
    return result


@register("commit_decision")
def on_action_approved(session: Session, org: Org, action: Action, member: Optional[Member] = None,
                       memory: Any = None) -> dict[str, Any]:
    """ACTION_HANDLERS['commit_decision']: called by the generic decide endpoint after approval."""
    return approve_commit(session, org, action, member, memory)


__all__ = [
    "CATEGORIES", "missing_info", "create_draft", "update_draft", "evaluate", "request_commit", "approve_commit",
    "on_action_approved", "projection_input", "serialize_decision", "get_decision", "stakes_level",
    "recommend_option", "find_option", "past_decisions",
]
