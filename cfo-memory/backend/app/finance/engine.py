from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Sequence

CENT = Decimal("0.01")


def q2(value: Decimal) -> Decimal:
    """Quantize monetary values deterministically to 2 decimal places."""
    if not isinstance(value, Decimal):
        raise TypeError(f"Currency must be Decimal, got {type(value).__name__}")
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LedgerTx:
    tx_id: str
    tenant_id: str
    tx_date: date
    amount: Decimal
    currency: str = "INR"
    description: str = ""


@dataclass(frozen=True)
class InvoiceRecord:
    invoice_id: str
    tenant_id: str
    direction: Literal["AR", "AP"]
    counterparty: str
    issue_date: date
    due_date: date
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    paid_amount: Decimal = Decimal("0.00")
    currency: str = "INR"
    discretionary: bool = False
    disputed: bool = False
    dispute_reason: str = ""
    behavioral_delay_days: int = 0

    @property
    def outstanding(self) -> Decimal:
        return q2(max(Decimal("0.00"), self.total - self.paid_amount))


@dataclass(frozen=True)
class RecurringItem:
    item_id: str
    tenant_id: str
    label: str
    direction: Literal["IN", "OUT"]
    amount: Decimal
    cadence_days: int
    next_date: date
    currency: str = "INR"
    discretionary: bool = False


@dataclass(frozen=True)
class WeekProjection:
    week: int
    week_start: date
    week_end: date
    opening_cash: Decimal
    inflows: Decimal
    outflows: Decimal
    net_change: Decimal
    closing_cash: Decimal


@dataclass(frozen=True)
class ScenarioForecast:
    scenario: Literal["base", "downside", "upside"]
    currency: str
    min_cash_reserve: Decimal
    weeks: tuple[WeekProjection, ...]
    first_shortfall_week: int | None
    lowest_closing_cash: Decimal


def validate_invoice_totals(inv: InvoiceRecord) -> list[str]:
    """Validate arithmetic consistency and non-negative totals on an invoice."""
    errors: list[str] = []
    if q2(inv.subtotal + inv.tax) != q2(inv.total):
        errors.append(
            f"Invoice {inv.invoice_id}: subtotal ({inv.subtotal}) + tax ({inv.tax}) != total ({inv.total})"
        )
    if inv.total < Decimal("0.00") or inv.paid_amount < Decimal("0.00"):
        errors.append(f"Invoice {inv.invoice_id}: negative monetary values not allowed")
    if inv.due_date < inv.issue_date:
        errors.append(f"Invoice {inv.invoice_id}: due_date precedes issue_date")
    return errors


def require_single_currency(currencies: Sequence[str], expected: str) -> None:
    for cur in currencies:
        if cur != expected:
            raise ValueError(
                f"Mixed currencies ({cur} vs {expected}) require an explicit dated FX rate"
            )


def compute_cash_position(
    opening_balance: Decimal,
    transactions: Sequence[LedgerTx],
    as_of_date: date,
    currency: str = "INR",
) -> Decimal:
    require_single_currency([t.currency for t in transactions], currency)
    delta = sum(
        (t.amount for t in transactions if t.tx_date <= as_of_date),
        start=Decimal("0.00"),
    )
    return q2(opening_balance + delta)


def compute_receivables_aging(
    invoices: Sequence[InvoiceRecord],
    as_of_date: date,
    currency: str = "INR",
) -> dict[str, Decimal]:
    ar = [i for i in invoices if i.direction == "AR" and i.outstanding > Decimal("0.00")]
    require_single_currency([i.currency for i in ar], currency)
    buckets = {
        "current": Decimal("0.00"),
        "1_30_days": Decimal("0.00"),
        "31_60_days": Decimal("0.00"),
        "61_plus_days": Decimal("0.00"),
        "total": Decimal("0.00"),
    }
    for inv in ar:
        days_overdue = (as_of_date - inv.due_date).days
        amt = inv.outstanding
        if days_overdue <= 0:
            buckets["current"] = q2(buckets["current"] + amt)
        elif days_overdue <= 30:
            buckets["1_30_days"] = q2(buckets["1_30_days"] + amt)
        elif days_overdue <= 60:
            buckets["31_60_days"] = q2(buckets["31_60_days"] + amt)
        else:
            buckets["61_plus_days"] = q2(buckets["61_plus_days"] + amt)
        buckets["total"] = q2(buckets["total"] + amt)
    return buckets


def _expand_recurring_events(
    items: Sequence[RecurringItem],
    start_date: date,
    end_date: date,
    currency: str,
) -> list[tuple[date, Literal["IN", "OUT"], Decimal, bool]]:
    require_single_currency([r.currency for r in items], currency)
    events: list[tuple[date, Literal["IN", "OUT"], Decimal, bool]] = []
    for item in items:
        if item.cadence_days <= 0:
            raise ValueError(f"Invalid cadence_days={item.cadence_days} for {item.item_id}")
        cur_date = item.next_date
        while cur_date <= end_date:
            if cur_date >= start_date:
                events.append((cur_date, item.direction, q2(item.amount), item.discretionary))
            cur_date += timedelta(days=item.cadence_days)
    return events


def build_13_week_forecast(
    as_of_date: date,
    opening_cash: Decimal,
    invoices: Sequence[InvoiceRecord],
    recurring_items: Sequence[RecurringItem],
    min_cash_reserve: Decimal = Decimal("0.00"),
    currency: str = "INR",
) -> dict[Literal["base", "downside", "upside"], ScenarioForecast]:
    """Deterministic 13-week cash outlook across base, downside, and upside scenarios."""
    require_single_currency([i.currency for i in invoices], currency)
    horizon_end = as_of_date + timedelta(days=13 * 7 - 1)
    recurring_events = _expand_recurring_events(recurring_items, as_of_date, horizon_end, currency)

    scenario_params: dict[Literal["base", "downside", "upside"], tuple[Decimal, int, Decimal]] = {
        # (ar_collection_multiplier, ar_delay_days, ap_discretionary_multiplier)
        "base": (Decimal("1.00"), 0, Decimal("1.00")),
        "downside": (Decimal("0.75"), 14, Decimal("1.00")),
        "upside": (Decimal("1.00"), -3, Decimal("0.85")),
    }

    results: dict[Literal["base", "downside", "upside"], ScenarioForecast] = {}
    for scenario, (ar_mult, ar_delay_days, disc_ap_mult) in scenario_params.items():
        cash = q2(opening_cash)
        weeks: list[WeekProjection] = []
        first_shortfall: int | None = None
        lowest = cash

        for w in range(1, 14):
            w_start = as_of_date + timedelta(days=(w - 1) * 7)
            w_end = w_start + timedelta(days=6)
            inflow = Decimal("0.00")
            outflow = Decimal("0.00")

            for inv in invoices:
                if inv.outstanding <= Decimal("0.00"):
                    continue
                if inv.direction == "AR":
                    if inv.disputed:
                        continue
                    expected_date = max(
                        as_of_date,
                        inv.due_date + timedelta(days=inv.behavioral_delay_days + ar_delay_days),
                    )
                    if w_start <= expected_date <= w_end:
                        inflow = q2(inflow + inv.outstanding * ar_mult)
                else:
                    expected_date = max(as_of_date, inv.due_date)
                    if w_start <= expected_date <= w_end:
                        mult = disc_ap_mult if inv.discretionary else Decimal("1.00")
                        outflow = q2(outflow + inv.outstanding * mult)

            for ev_date, direction, amt, discretionary in recurring_events:
                if w_start <= ev_date <= w_end:
                    if direction == "IN":
                        inflow = q2(inflow + amt)
                    else:
                        mult = disc_ap_mult if discretionary else Decimal("1.00")
                        outflow = q2(outflow + amt * mult)

            net = q2(inflow - outflow)
            closing = q2(cash + net)
            if closing < min_cash_reserve and first_shortfall is None:
                first_shortfall = w
            if closing < lowest:
                lowest = closing

            weeks.append(
                WeekProjection(
                    week=w,
                    week_start=w_start,
                    week_end=w_end,
                    opening_cash=cash,
                    inflows=inflow,
                    outflows=outflow,
                    net_change=net,
                    closing_cash=closing,
                )
            )
            cash = closing

        results[scenario] = ScenarioForecast(
            scenario=scenario,
            currency=currency,
            min_cash_reserve=q2(min_cash_reserve),
            weeks=tuple(weeks),
            first_shortfall_week=first_shortfall,
            lowest_closing_cash=lowest,
        )

    return results


def split_dispute_and_late_ar(
    invoices: Sequence[InvoiceRecord],
    as_of_date: date,
    currency: str = "INR",
) -> dict[str, list[InvoiceRecord]]:
    """Separate disputed/blocked invoices from late collectible invoices."""
    ar = [i for i in invoices if i.direction == "AR" and i.outstanding > Decimal("0.00")]
    require_single_currency([i.currency for i in ar], currency)
    disputed: list[InvoiceRecord] = []
    overdue_collectible: list[InvoiceRecord] = []
    for inv in ar:
        if inv.disputed:
            disputed.append(inv)
        elif inv.due_date < as_of_date:
            overdue_collectible.append(inv)
    return {"disputed": disputed, "overdue_collectible": overdue_collectible}


def simulate_discount_vs_stretch(
    ar_target_amount: Decimal,
    early_discount_pct: Decimal,
    ap_stretch_amount: Decimal,
    baseline_lowest_cash: Decimal,
) -> dict[str, Decimal]:
    """Compare net cash impact of early-pay discount vs. supplier bill stretch."""
    discount_cost = q2(ar_target_amount * (early_discount_pct / Decimal("100")))
    net_ar_boost = q2(ar_target_amount - discount_cost)
    with_discount_lowest = q2(baseline_lowest_cash + net_ar_boost)
    with_stretch_lowest = q2(baseline_lowest_cash + ap_stretch_amount)
    return {
        "discount_cost": discount_cost,
        "net_ar_boost": net_ar_boost,
        "with_discount_lowest_cash": with_discount_lowest,
        "with_stretch_lowest_cash": with_stretch_lowest,
    }
