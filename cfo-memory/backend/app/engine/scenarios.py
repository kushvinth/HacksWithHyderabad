"""Decision options and evaluation (spec §10.2, §10.3, §10.7).

Every option is a set of added/removed events re-run through the full curve (§7.5): impact is
never added to a single number. Verdict: unsafe (negative day, protected payment at risk or
statutory exposure) / tight (under floor) / safe. Reason lines come from app.narrator.templates.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Iterable, Mapping, Sequence

from app.narrator import templates as T

from .arbitrage import evaluate_arbitrage
from .cash import apply_option, compare, day_of, expected_date, project
from .errors import EngineError
from .money import ZERO, pct2, q2, to_decimal
from .statutory.labour import hiring_cost, hiring_events
from .statutory.msme_payables import LEGACY, TaxRegime, disallowed_amount, fiscal_year_end, tax_hit
from .types import (
    DejaVuMatch,
    EngineEvent,
    Evaluation,
    FaultLine,
    OptionResult,
    OptionSpec,
    Projection,
    ProjectionInput,
    Shift,
    StatutoryExposure,
    StatutoryPayable,
)

DECLINE_KINDS = {"decline", "defer", "dont", "pay_net", "pay_full", "wait"}


# ---- option builders (§10.2) ----------------------------------------------------------------

def default_advance_pct(stakes_level: int) -> Decimal:
    """35% at stakes level 3, else 30%."""
    return Decimal("0.35") if stakes_level >= 3 else Decimal("0.30")


def credit_order_options(
    inp: ProjectionInput,
    *,
    order_id: str,
    customer_id: str,
    customer_name: str,
    amount: object,
    nominal_date: date,
    costs: Sequence[EngineEvent] = (),
    statutory: Sequence[StatutoryPayable] = (),
    stakes_level: int = 1,
    advance_pct: object | None = None,
    advance_date: date | None = None,
    discount_apr: object | None = None,
    shorter_terms_days: int | None = None,
    documents: Iterable[str] = (),
) -> tuple[OptionSpec, ...]:
    """accept as-is / with advance / with invoice discounting / shorter terms / decline."""
    a = q2(amount)
    pct = to_decimal(advance_pct) if advance_pct is not None else default_advance_pct(stakes_level)
    adv_date = advance_date or inp.as_of
    docs = frozenset(documents)
    costs = tuple(costs)
    statutory = tuple(statutory)

    def receivable(value: Decimal, when: date, suffix: str = "") -> EngineEvent:
        return EngineEvent(
            event_id=f"{order_id}-receivable{suffix}", label=f"{customer_name} order", amount=value,
            nominal_date=when, category="receivable", counterparty_id=customer_id, documents=docs,
            invoice_id=f"{order_id}-receivable{suffix}",
        )

    base_meta = {"order_id": order_id, "customer_id": customer_id, "order_amount": a,
                 "receivable_event_id": f"{order_id}-receivable", "advance_day": day_of(inp.as_of, adv_date)}
    options = [
        OptionSpec(f"{order_id}:accept", "Accept as-is", "accept_as_is",
                   add=(receivable(a, nominal_date),) + costs, statutory=statutory, meta=dict(base_meta)),
    ]
    advance = q2(a * pct)
    options.append(OptionSpec(
        f"{order_id}:advance", f"Accept with {pct2(pct).normalize():f}% advance", "accept_with_advance",
        add=(
            EngineEvent(f"{order_id}-advance", f"{customer_name} advance", advance, adv_date, category="advance"),
            receivable(q2(a - advance), nominal_date),
        ) + costs,
        statutory=statutory, meta={**base_meta, "advance_pct": pct, "advance_amount": advance},
    ))
    if discount_apr is not None:
        r = to_decimal(discount_apr)
        settle, _ = expected_date(receivable(a, nominal_date), inp, "memory")
        settle = settle or nominal_date
        days = max(0, (settle - adv_date).days)
        with localcontext() as ctx:
            ctx.prec = 34
            proceeds = q2(a * (1 - r * Decimal(days) / Decimal(365)))
        options.append(OptionSpec(
            f"{order_id}:discounting", "Accept with invoice discounting", "accept_with_discounting",
            add=(EngineEvent(f"{order_id}-discounted", f"{customer_name} invoice discounted", proceeds,
                             adv_date, category="financing"),) + costs,
            statutory=statutory,
            meta={**base_meta, "discount_apr": r, "discount_days": days, "proceeds": proceeds},
        ))
    if shorter_terms_days is not None:
        options.append(OptionSpec(
            f"{order_id}:shorter_terms", f"Accept on {shorter_terms_days}-day terms", "shorter_terms",
            add=(receivable(a, inp.as_of + timedelta(days=shorter_terms_days)),) + costs,
            statutory=statutory, meta={**base_meta, "terms_days": shorter_terms_days},
        ))
    options.append(OptionSpec(f"{order_id}:decline", "Decline", "decline", meta=dict(base_meta)))
    return tuple(options)


def largest_shifted_inflow(inp: ProjectionInput) -> Shift | None:
    """The biggest inflow memory mode moves (anchors split/wait)."""
    shifts = [s for s in project(inp, "memory").shifted if s.amount > 0]
    return max(shifts, key=lambda s: (s.amount, -s.expected_day)) if shifts else None


def purchase_options(
    inp: ProjectionInput,
    *,
    purchase_id: str,
    label: str,
    amount: object,
    order_date: date,
    supplier_id: str | None = None,
    protected: bool = False,
) -> tuple[OptionSpec, ...]:
    """buy now / split 50-50 (second half on the largest shifted inflow's day) / wait for it."""
    a = q2(amount)

    def out(value: Decimal, when: date, suffix: str) -> EngineEvent:
        return EngineEvent(f"{purchase_id}{suffix}", label, -value, when, category="purchase",
                           discretionary=not protected, protected=protected, counterparty_id=supplier_id)

    options = [OptionSpec(f"{purchase_id}:buy_now", "Buy now", "buy_now", add=(out(a, order_date, ""),))]
    anchor = largest_shifted_inflow(inp)
    if anchor is not None:
        wait_date = max(anchor.expected_date, order_date)
        half = q2(a / 2)
        meta = {"anchor_event_id": anchor.event_id, "anchor_day": anchor.expected_day}
        options.append(OptionSpec(
            f"{purchase_id}:split", "Split 50/50", "split",
            add=(out(half, order_date, "-1"), out(q2(a - half), wait_date, "-2")), meta=meta,
        ))
        options.append(OptionSpec(f"{purchase_id}:wait", f"Wait for {anchor.label}", "wait",
                                  add=(out(a, wait_date, ""),), meta=meta))
    return tuple(options)


def _find(inp: ProjectionInput, event_id: str) -> EngineEvent:
    for event in inp.events:
        if event.event_id == event_id:
            return event
    raise EngineError("event_not_found", f"event {event_id} not in input", status=404)


def discount_options(inp: ProjectionInput, *, event_id: str, discount: object, pay_by: date) -> tuple[OptionSpec, ...]:
    """AR early-pay offer: inflow moves to pay_by at A x (1 - d) / don't."""
    event = _find(inp, event_id)
    d = to_decimal(discount)
    offered = q2(event.amount * (1 - d))
    return (
        OptionSpec(f"{event_id}:discount", f"Offer {pct2(d).normalize():f}% early-pay discount", "discount",
                   add=(EngineEvent(f"{event_id}-early", f"{event.label} (early pay)", offered, pay_by,
                                    category="receivable"),),
                   remove=(event_id,), meta={"discount": d, "proceeds": offered, "cost": q2(event.amount - offered)}),
        OptionSpec(f"{event_id}:dont", "Don't offer a discount", "dont"),
    )


def supplier_stretch_options(inp: ProjectionInput, *, event_id: str, defer_to: date) -> tuple[OptionSpec, ...]:
    """Split or defer a discretionary bill / pay in full. Protected dues cannot be stretched."""
    event = _find(inp, event_id)
    if event.protected or not event.discretionary:
        raise EngineError("cannot_stretch", f"{event.label} is protected or statutory and can't be stretched")
    half = q2(event.amount / 2)
    return (
        OptionSpec(f"{event_id}:split", "Split the bill", "split", remove=(event_id,), add=(
            EngineEvent(f"{event_id}-1", event.label, half, event.nominal_date, event.category,
                        discretionary=True, counterparty_id=event.counterparty_id),
            EngineEvent(f"{event_id}-2", event.label, q2(event.amount - half), defer_to, event.category,
                        discretionary=True, counterparty_id=event.counterparty_id),
        )),
        OptionSpec(f"{event_id}:defer", "Defer the bill", "defer_bill", remove=(event_id,), add=(
            EngineEvent(f"{event_id}-deferred", event.label, event.amount, defer_to, event.category,
                        discretionary=True, counterparty_id=event.counterparty_id),
        )),
        OptionSpec(f"{event_id}:pay_full", "Pay in full", "pay_full"),
    )


def early_pay_options(
    inp: ProjectionInput, *, event_id: str, discount: object, discount_days: int, net_days: int,
    credit_apr: object, credit_headroom: object | None = None,
) -> tuple[OptionSpec, ...]:
    """Take an AP discount on the credit line (§8.3) / pay on net terms. Bill nominal = net date."""
    event = _find(inp, event_id)
    amount = -event.amount
    arb = evaluate_arbitrage(amount, discount, discount_days, net_days, credit_apr, credit_headroom)
    pay_on = event.nominal_date - timedelta(days=net_days - discount_days)
    take = OptionSpec(
        f"{event_id}:take_discount", "Take the discount on the credit line", "take_discount",
        remove=(event_id,),
        add=(
            EngineEvent(f"{event_id}-draw", "Credit line draw", arb.net_payable, pay_on, "credit_draw"),
            EngineEvent(f"{event_id}-early", f"{event.label} (discounted)", -arb.net_payable, pay_on,
                        event.category, counterparty_id=event.counterparty_id),
            EngineEvent(f"{event_id}-repay", "Credit line repayment", -(arb.net_payable + arb.draw_cost),
                        event.nominal_date, "credit_repay", protected=True),
        ),
        meta={"arbitrage": arb},
    )
    return take, OptionSpec(f"{event_id}:pay_net", "Pay on net terms", "pay_net", meta={"arbitrage": arb})


def hire_options(
    inp: ProjectionInput, *, annual_ctc: object, proposed_basic_da: object = 0, headcount: int = 1,
    first_payday: date | None = None,
) -> tuple[OptionSpec, ...]:
    """Hire at the proposed CTC (recurring §8.5 events) / defer."""
    cost = hiring_cost(annual_ctc, proposed_basic_da, headcount)
    start = first_payday or inp.as_of + timedelta(days=30)
    events = hiring_events(cost, start, inp.as_of + timedelta(days=inp.horizon_days))
    return (
        OptionSpec("hire:now", f"Hire {headcount}", "hire", add=events, meta={"hiring_cost": cost}),
        OptionSpec("hire:defer", "Defer hiring", "defer"),
    )


# ---- déjà vu (§10.7) --------------------------------------------------------------------------

@dataclass(frozen=True)
class PastDecision:
    decision_id: str
    title: str
    month: str
    status: str
    broke_assumption: bool
    breached_floor: bool
    counterparty_ids: frozenset[str]
    condition_document: str | None = None
    outcome_summary: str = ""
    citations: tuple[str, ...] = ()


def match_deja_vu(
    past: Sequence[PastDecision], counterparty_id: str | None, condition_document: str | None = None
) -> tuple[DejaVuMatch, ...]:
    """Verified past decisions whose outcome broke an assumption/floor on the same counterparty."""
    if not counterparty_id:
        return ()
    matches = []
    for p in past:
        if p.status != "verified" or not (p.broke_assumption or p.breached_floor):
            continue
        if counterparty_id not in p.counterparty_ids:
            continue
        if condition_document and p.condition_document != condition_document:
            continue
        matches.append(DejaVuMatch(p.decision_id, p.title, p.month, p.outcome_summary, tuple(p.citations)))
    return tuple(matches)


# ---- evaluation (§10.3) -----------------------------------------------------------------------

def statutory_exposures(
    memory: Projection, payables: Sequence[StatutoryPayable], regime: TaxRegime | None
) -> tuple[StatutoryExposure, ...]:
    """§8.2: exposure when the payment can't be made by the statutory due day and cash only recovers after 31 March.

    When the payable's cash event is booked after its statutory due day (an imported bill dated on the
    invoice's 60-day terms while §43B(h) allows 15/45 days), the closing on the due day does not yet
    include the payment, so "can't be made" means closing(due_day) - payment < 0, and the payment is only
    counted on the days before its booked day.
    """
    out: list[StatutoryExposure] = []
    counted = {ref.event_id: ref for ref in memory.counted}
    for payable in payables:
        if payable.status == "excluded":
            continue
        due_day = day_of(memory.as_of, payable.due_date)
        if due_day > memory.horizon_days:
            continue
        ref = counted.get(payable.event_id)
        event_day = ref.day if ref is not None else None
        late_booked = event_day is not None and event_day > due_day
        pending = abs(ref.amount) if late_booked and ref is not None else ZERO

        def _closing(point_day: int, point_closing: Decimal) -> Decimal:
            # Before the booked day the payment hasn't left the projection yet: take it out here.
            return point_closing - pending if late_booked and point_day < (event_day or 0) else point_closing

        if _closing(due_day, memory.closing_on(due_day)) >= 0:
            continue
        start = max(0, due_day)
        payable_day = next((p.day for p in memory.series[start:] if _closing(p.day, p.closing) >= 0), None)
        year_end = fiscal_year_end(payable.due_date)
        if payable_day is not None and memory.as_of + timedelta(days=payable_day) <= year_end:
            continue
        used = regime or LEGACY  # unknown regime: report the upper end of the range (fail closed)
        disallowed = disallowed_amount(payable.amount, payable.gst_amount, payable.itc_claimed)
        out.append(StatutoryExposure(
            kind="sec43bh", event_id=payable.event_id, supplier_name=payable.supplier_name,
            due_date=payable.due_date, due_day=due_day, payable_day=payable_day, disallowed=disallowed,
            effective_rate=used.rate, tax_hit=tax_hit(disallowed, used),
            verified=regime is not None and payable.status == "applies",
        ))
    return tuple(out)


def _verdict(memory: Projection, exposures: Sequence[StatutoryExposure]) -> str:
    if memory.first_negative_day is not None or memory.protected_at_risk or exposures:
        return "unsafe"
    if memory.first_breach_day is not None:
        return "tight"
    return "safe"


def _reasons(memory: Projection, exposures: Sequence[StatutoryExposure], names: Mapping[str, str]) -> tuple[str, ...]:
    lines: list[str] = []
    if memory.protected_at_risk:
        risk = memory.protected_at_risk[0]
        late = [s for s in memory.shifted if s.amount > 0 and s.expected_day > s.nominal_day
                and s.expected_day > (risk.day or 0)]
        if late:
            shift = max(late, key=lambda s: s.amount)
            customer = names.get(shift.counterparty_id or "", shift.label)
            lines.append(T.reason_protected_at_risk(customer, shift.expected_day, shift.nominal_day,
                                                    risk.label, risk.day or 0))
        else:
            lines.append(T.reason_negative(risk.label, risk.day or 0))
    for exposure in exposures:
        lines.append(T.reason_statutory(exposure.supplier_name, exposure.due_date, exposure.tax_hit))
    if memory.first_breach_day is not None:
        lines.append(T.reason_breach(memory.floor, memory.days_under_floor, memory.first_breach_day))
    if not lines:
        lines.append(T.reason_safe(memory.lowest, memory.lowest_day))
    return tuple(lines)


def _deja_vu_for(memory: Projection, past: Sequence[PastDecision]) -> tuple[DejaVuMatch, ...]:
    if not past:
        return ()
    shifts = [s for s in memory.shifted if s.amount > 0]
    if shifts:
        top = max(shifts, key=lambda s: s.amount)
        return match_deja_vu(past, top.counterparty_id, top.condition_document)
    if memory.protected_at_risk:
        return match_deja_vu(past, memory.protected_at_risk[0].counterparty_id)
    return ()


def advance_fault_line(
    memory: Projection, order_amount: object, advance_day: int, expected_day: int
) -> FaultLine:
    """Minimum advance share (as %) for no negative day, and for staying at or above the floor.

    Moving a share `a` of the order to advance_day raises closing by a x A on days in
    [advance_day, expected_day) and leaves later days unchanged."""
    amount = to_decimal(order_amount)

    def needed(threshold: Decimal) -> Decimal | None:
        share = ZERO
        for point in memory.series:
            gap = threshold - point.closing
            if gap <= 0:
                continue
            if not (advance_day <= point.day < expected_day):
                return None
            share = max(share, gap / amount)
        return None if share > 1 else pct2(share)

    return FaultLine(no_statutory_risk_pct=needed(ZERO), safe_pct=needed(memory.floor))


def evaluate_option(
    inp: ProjectionInput, spec: OptionSpec, *, regime: TaxRegime | None = None,
    past_decisions: Sequence[PastDecision] = (), names: Mapping[str, str] | None = None,
) -> OptionResult:
    """Full re-run of one option in both modes plus statutory checks, verdict and reasons."""
    comparison = compare(apply_option(inp, spec))
    memory = comparison.memory
    exposures = statutory_exposures(memory, spec.statutory, regime)
    reasons = _reasons(memory, exposures, names or {})
    return OptionResult(
        option_id=spec.option_id, label=spec.label, kind=spec.kind, books=comparison.books,
        memory=memory, statutory=exposures, verdict=_verdict(memory, exposures), reason=reasons[0],
        reasons=reasons, deja_vu=_deja_vu_for(memory, past_decisions), meta=spec.meta,
    )


def recommend(results: Sequence[OptionResult]) -> str | None:
    """Safe with highest lowest; else tight with highest lowest; else decline/defer."""
    for verdict in ("safe", "tight"):
        pool = [r for r in results if r.verdict == verdict]
        if pool:
            return max(pool, key=lambda r: (r.memory.lowest, -results.index(r))).option_id
    fallback = next((r for r in results if r.kind in DECLINE_KINDS), None)
    return fallback.option_id if fallback else None


def evaluate_options(
    inp: ProjectionInput, options: Sequence[OptionSpec], *, regime: TaxRegime | None = None,
    past_decisions: Sequence[PastDecision] = (), names: Mapping[str, str] | None = None,
) -> Evaluation:
    """Evaluate all options (§10.3), pick the recommended one and, for orders, the fault line."""
    results = tuple(
        evaluate_option(inp, spec, regime=regime, past_decisions=past_decisions, names=names)
        for spec in options
    )
    fault: FaultLine | None = None
    as_is = next((r for r in results if r.kind == "accept_as_is"), None)
    if as_is is not None:
        receivable_id = as_is.meta.get("receivable_event_id")
        ref = next((c for c in as_is.memory.counted if c.event_id == receivable_id), None)
        expected = ref.day if ref is not None else as_is.memory.horizon_days + 1
        fault = advance_fault_line(as_is.memory, as_is.meta["order_amount"],
                                   int(as_is.meta.get("advance_day", 0)), expected)
    return Evaluation(options=results, recommended_id=recommend(results), fault_line=fault)
