"""Cash engine (spec §7.2-§7.5): books vs memory projection over a daily horizon.

Pure and deterministic. closing[d] = opening + sum(amount(e)) for counted e with day(e) <= d,
for d = 0..horizon_days. Overdue outflows (nominal before Day 0) are placed on Day 0; overdue
inflows without memory evidence go to overdue_unscheduled.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from .money import ZERO, q2
from .types import (
    Comparison,
    DayPoint,
    EngineEvent,
    EventRef,
    Mode,
    OptionSpec,
    Projection,
    ProjectionInput,
    Shift,
)


def day_of(as_of: date, when: date) -> int:
    """Business-day offset from Day 0 (calendar days)."""
    return (when - as_of).days


def _ref(event: EngineEvent, day: int | None, when: date | None) -> EventRef:
    return EventRef(
        event_id=event.event_id,
        label=event.label,
        amount=event.amount,
        day=day,
        date=when,
        category=event.category,
        counterparty_id=event.counterparty_id,
        protected=event.protected,
    )


def expected_date(
    event: EngineEvent, inp: ProjectionInput, mode: Mode, downside: bool = False
) -> tuple[date | None, Shift | None]:
    """§7.2 expected date. Returns (None, None) for an overdue inflow with no evidence."""
    as_of = inp.as_of
    if mode == "memory" and event.amount > 0:
        promise_key = event.invoice_id or event.event_id
        promised = inp.promises.get(promise_key)
        if promised is not None:
            expected = max(promised, as_of)
            shift = None
            if expected != event.nominal_date:
                shift = Shift(
                    event_id=event.event_id, label=event.label, amount=event.amount,
                    counterparty_id=event.counterparty_id, nominal_date=event.nominal_date,
                    nominal_day=day_of(as_of, event.nominal_date), expected_date=expected,
                    expected_day=day_of(as_of, expected), reason="promise", source="promise",
                )
            return expected, shift
        profile = inp.profiles.get(event.counterparty_id) if event.counterparty_id else None
        if profile is not None:
            delay = profile.delay_for(event.documents, downside=downside)
            expected = event.nominal_date + timedelta(days=delay)
            if expected < as_of:
                overdue_days = (as_of - event.nominal_date).days
                expected = as_of + timedelta(days=max(0, delay - overdue_days))
            shift = None
            if expected != event.nominal_date:
                shift = Shift(
                    event_id=event.event_id, label=event.label, amount=event.amount,
                    counterparty_id=event.counterparty_id, nominal_date=event.nominal_date,
                    nominal_day=day_of(as_of, event.nominal_date), expected_date=expected,
                    expected_day=day_of(as_of, expected), reason="profile", source=profile.source,
                    delay_days=delay, profile_id=profile.profile_id,
                    condition_document=profile.condition_document,
                )
            return expected, shift
    if event.nominal_date < as_of:
        if event.amount > 0:
            return None, None
        return as_of, None
    return event.nominal_date, None


def project(inp: ProjectionInput, mode: Mode = "memory", *, downside: bool = False) -> Projection:
    """Run the daily projection in books or memory mode (§7.3, §7.4)."""
    if mode not in ("books", "memory"):
        raise ValueError(f"unknown mode {mode!r}")
    horizon = inp.horizon_days
    held: list[EventRef] = []
    overdue: list[EventRef] = []
    beyond: list[EventRef] = []
    counted: list[EventRef] = []
    shifted: list[Shift] = []
    by_day: dict[int, list[EngineEvent]] = defaultdict(list)

    for event in sorted(inp.events, key=lambda e: (e.nominal_date, e.event_id)):
        if event.on_hold:
            held.append(_ref(event, None, None))
            continue
        when, shift = expected_date(event, inp, mode, downside)
        if when is None:
            overdue.append(_ref(event, None, None))
            continue
        day = day_of(inp.as_of, when)
        if day > horizon:
            beyond.append(_ref(event, day, when))
            continue
        if shift is not None:
            shifted.append(shift)
        by_day[day].append(event)
        counted.append(_ref(event, day, when))

    series: list[DayPoint] = []
    running = inp.opening
    for day in range(horizon + 1):
        inflow = sum((e.amount for e in by_day.get(day, ()) if e.amount > 0), ZERO)
        outflow = sum((-e.amount for e in by_day.get(day, ()) if e.amount < 0), ZERO)
        running = q2(running + inflow - outflow)
        series.append(DayPoint(day, inp.as_of + timedelta(days=day), q2(inflow), q2(outflow), running))

    lowest_point = min(series, key=lambda p: (p.closing, p.day))
    first_breach = next((p.day for p in series if p.closing < inp.floor), None)
    first_negative = next((p.day for p in series if p.closing < 0), None)
    under = sum(1 for p in series if p.closing < inp.floor)
    at_risk = tuple(
        ref for ref in counted
        if ref.protected and ref.amount < 0 and ref.day is not None and series[ref.day].closing < 0
    )
    return Projection(
        mode=mode, as_of=inp.as_of, opening=inp.opening, floor=inp.floor, horizon_days=horizon,
        series=tuple(series), lowest=lowest_point.closing, lowest_day=lowest_point.day,
        first_breach_day=first_breach, first_negative_day=first_negative, days_under_floor=under,
        protected_at_risk=at_risk, shifted=tuple(shifted), held=tuple(held),
        overdue_unscheduled=tuple(overdue), beyond_horizon=tuple(beyond), counted=tuple(counted),
    )


def compare(inp: ProjectionInput, *, downside: bool = False) -> Comparison:
    """Run books and memory modes and diff them (§7.5)."""
    books = project(inp, "books")
    memory = project(inp, "memory", downside=downside)
    responsible = tuple(
        s for s in memory.shifted if s.expected_day > s.nominal_day and s.amount > 0
    )
    return Comparison(
        books=books,
        memory=memory,
        lowest_delta=q2(memory.lowest - books.lowest),
        breach_moved=books.first_breach_day != memory.first_breach_day,
        responsible_shifts=responsible,
    )


def apply_option(inp: ProjectionInput, option: OptionSpec) -> ProjectionInput:
    """Return a new input with the option's removals and additions applied (full re-run follows)."""
    removed = set(option.remove)
    events = tuple(e for e in inp.events if e.event_id not in removed) + tuple(option.add)
    return replace(inp, events=events)


def counted_total(projection: Projection) -> Decimal:
    """Sum of counted amounts (property: equals closing[h] - opening)."""
    return q2(sum((ref.amount for ref in projection.counted), ZERO))
