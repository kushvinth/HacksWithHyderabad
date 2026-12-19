"""True cash buffer days and encumbered runway (spec §8.1, T4.4)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .money import ZERO, q1, q2, to_decimal

SECTOR_MEDIAN_DAYS: dict[str, int] = {
    "restaurants": 16,
    "retail": 19,
    "general": 27,
    "manufacturing": 27,
    "professional_services": 33,
}


@dataclass(frozen=True)
class BufferResult:
    reconciled_cash: Decimal
    encumbered: Decimal
    unencumbered: Decimal
    deficit: Decimal  # > 0 when encumbrances exceed cash
    daily_fixed: Decimal
    buffer_days: Decimal
    floor_days: int
    floor: Decimal
    sector: str
    sector_median_days: int | None
    inputs: dict


def daily_fixed_outflow(fixed_monthly_outflow: object) -> Decimal:
    """fixed_monthly_outflow / 30, to paise."""
    return q2(to_decimal(fixed_monthly_outflow) / 30)


def floor_amount(floor_days: int, fixed_monthly_outflow: object) -> Decimal:
    """floor = floor_days x monthly / 30 at full precision, quantised once (Apex: 15 x 60,000 = 9,00,000)."""
    return q2(to_decimal(fixed_monthly_outflow) * floor_days / 30)


def buffer_days(
    reconciled_cash: object,
    fixed_monthly_outflow: object,
    encumbrances: Iterable[object] = (),
    floor_days: int = 15,
    sector: str = "manufacturing",
) -> BufferResult:
    """§8.1 buffer days: max(0, cash - encumbered) / daily_fixed, to 0.1 day."""
    cash = q2(reconciled_cash)
    encumbered = q2(sum((to_decimal(x) for x in encumbrances), ZERO))
    unencumbered = q2(cash - encumbered)
    monthly = to_decimal(fixed_monthly_outflow)
    if monthly <= 0:
        raise ValueError("fixed_monthly_outflow must be positive")
    daily = daily_fixed_outflow(monthly)  # display only; the maths below stays at full precision (§8.1)
    days = q1(max(ZERO, unencumbered) * 30 / monthly)
    return BufferResult(
        reconciled_cash=cash,
        encumbered=encumbered,
        unencumbered=unencumbered,
        deficit=q2(-unencumbered) if unencumbered < 0 else ZERO,
        daily_fixed=daily,
        buffer_days=days,
        floor_days=floor_days,
        floor=floor_amount(floor_days, monthly),
        sector=sector,
        sector_median_days=SECTOR_MEDIAN_DAYS.get(sector),
        inputs={
            "reconciled_cash": str(cash),
            "encumbered": str(encumbered),
            "fixed_monthly_outflow": str(q2(fixed_monthly_outflow)),
            "formula": "max(0, cash - encumbered) / (fixed_monthly_outflow / 30)",
        },
    )


@dataclass(frozen=True)
class Runway:
    apparent_months: Decimal
    true_months: Decimal


def runway_months(cash: object, encumbered: object, monthly_outflow: object) -> Runway:
    """Apparent vs encumbrance-adjusted runway in months, to 0.1 (G2)."""
    monthly = to_decimal(monthly_outflow)
    if monthly <= 0:
        raise ValueError("monthly_outflow must be positive")
    c = to_decimal(cash)
    return Runway(
        apparent_months=q1(c / monthly),
        true_months=q1(max(ZERO, c - to_decimal(encumbered)) / monthly),
    )


def buffer_days_impact(amount: object, fixed_monthly_outflow: object) -> Decimal:
    """Days of buffer consumed by a cash amount (e.g. blocked ITC, §8.4)."""
    monthly = to_decimal(fixed_monthly_outflow)
    return q1(to_decimal(amount) * 30 / monthly)
