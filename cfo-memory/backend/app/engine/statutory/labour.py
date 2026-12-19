"""Labour Code hiring simulator (spec §8.5, T4.3). State rules and PF ceiling flagged for CA."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ..money import q2, to_decimal
from ..types import EngineEvent

PF_RATE = Decimal("0.12")
GRATUITY_FACTOR = Decimal(15) / Decimal(26) / Decimal(12)


@dataclass(frozen=True)
class HiringCost:
    annual_ctc: Decimal
    basic_da: Decimal
    employer_pf: Decimal
    gratuity: Decimal
    baseline_basic_da: Decimal
    baseline_pf: Decimal
    baseline_gratuity: Decimal
    annual_delta: Decimal  # vs a 30%-basic structure
    monthly_delta: Decimal
    monthly_cash_per_head: Decimal
    headcount: int
    monthly_cash_total: Decimal


def hiring_cost(annual_ctc: object, proposed_basic_da: object = 0, headcount: int = 1) -> HiringCost:
    """basic_da = max(proposed, 50% of CTC); PF 12%; gratuity (15/26)/12 of basic_da."""
    ctc = q2(annual_ctc)
    basic = q2(max(to_decimal(proposed_basic_da), ctc * Decimal("0.50")))
    pf = q2(PF_RATE * basic)
    gratuity = q2(GRATUITY_FACTOR * basic)
    base30 = q2(ctc * Decimal("0.30"))
    pf30 = q2(PF_RATE * base30)
    gr30 = q2(GRATUITY_FACTOR * base30)
    delta = q2(pf + gratuity - pf30 - gr30)
    monthly_cash = q2((ctc + pf - pf30) / 12)  # gratuity is an accrued liability, not monthly cash
    return HiringCost(
        annual_ctc=ctc, basic_da=basic, employer_pf=pf, gratuity=gratuity,
        baseline_basic_da=base30, baseline_pf=pf30, baseline_gratuity=gr30,
        annual_delta=delta, monthly_delta=q2(delta / 12), monthly_cash_per_head=monthly_cash,
        headcount=headcount, monthly_cash_total=q2(monthly_cash * headcount),
    )


def hiring_events(cost: HiringCost, first_payday: date, until: date, prefix: str = "hire") -> tuple[EngineEvent, ...]:
    """Recurring monthly payroll outflows from first_payday through `until` (protected)."""
    events: list[EngineEvent] = []
    year, month, n = first_payday.year, first_payday.month, 0
    day = first_payday.day
    while True:
        try:
            when = date(year, month, day)
        except ValueError:
            when = date(year, month, 28)
        if when > until:
            break
        events.append(
            EngineEvent(
                event_id=f"{prefix}-{n}", label=f"Payroll for {cost.headcount} new hire(s)",
                amount=-cost.monthly_cash_total, nominal_date=when, category="payroll", protected=True,
            )
        )
        n += 1
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return tuple(events)
