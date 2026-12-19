"""GST guardian (spec §8.4, T2.2/T4.2): Sec 16(2)(aa) blocked ITC, Rule 37, Sec 16(4) cut-off.

IMS pending items and Rule 88D notices are P2 stubs (raise not_implemented).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..buffer import buffer_days_impact
from ..errors import not_implemented
from ..money import ZERO, q2, to_decimal


def gstr3b_payment_date(period_end: date) -> date:
    """GSTR-3B payment date: the 20th of the month after the tax period."""
    year = period_end.year + (1 if period_end.month == 12 else 0)
    month = 1 if period_end.month == 12 else period_end.month + 1
    return date(year, month, 20)


@dataclass(frozen=True)
class BlockedItcImpact:
    blocked_itc: Decimal
    payment_date: date
    buffer_days_impact: Decimal
    gst_holdback: str  # 'recommended'
    po_check_rate: Decimal


def blocked_itc_impact(blocked_itc: object, invoice_date: date, fixed_monthly_outflow: object) -> BlockedItcImpact:
    """Sec 16(2)(aa): ITC missing from GSTR-2B becomes cash on the next 3B date (G5: 4.5L -> 7.5 days)."""
    amount = q2(blocked_itc)
    return BlockedItcImpact(
        blocked_itc=amount,
        payment_date=gstr3b_payment_date(invoice_date),
        buffer_days_impact=buffer_days_impact(amount, fixed_monthly_outflow),
        gst_holdback="recommended",
        po_check_rate=Decimal("0.18"),
    )


@dataclass(frozen=True)
class Rule37Result:
    deadline: date
    alert_date: date
    past_deadline: bool
    reversal: Decimal
    interest: Decimal


def rule37_check(
    invoice_date: date,
    on: date,
    itc_claimed: object,
    unpaid_share: object,
    utilised_on: date | None = None,
) -> Rule37Result:
    """Rule 37: 180 days from invoice; reversal = unpaid_share x ITC; 18% p.a. interest (CA flag)."""
    deadline = invoice_date + timedelta(days=180)
    alert = invoice_date + timedelta(days=166)
    past = on > deadline and to_decimal(unpaid_share) > 0
    reversal = q2(to_decimal(unpaid_share) * to_decimal(itc_claimed)) if past else ZERO
    interest = ZERO
    if past and utilised_on is not None:
        days = max(0, (on - utilised_on).days)
        interest = q2(reversal * Decimal("0.18") * days / Decimal(365))
    return Rule37Result(deadline=deadline, alert_date=alert, past_deadline=past, reversal=reversal, interest=interest)


def sec16_4_cutoff(financial_year_end: date, gstr9_filed_on: date | None = None) -> date:
    """Sec 16(4): earlier of 30 November after the FY and the GSTR-9 filing date."""
    nov30 = date(financial_year_end.year, 11, 30)
    return min(nov30, gstr9_filed_on) if gstr9_filed_on else nov30


def ims_pending_alerts(*_args: object, **_kwargs: object) -> list:
    """IMS pending items (P2)."""
    raise not_implemented("gst.ims_pending_alerts")


def rule88d_alerts(*_args: object, **_kwargs: object) -> list:
    """Rule 88D 7-day notices (P2)."""
    raise not_implemented("gst.rule88d_alerts")
