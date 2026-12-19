"""Narration templates (spec §17.1, §14.3): reason lines, call scripts (en/hi), weekly brief,
and Indian money formatting (₹5,53,696 exact, ₹5.5L compact). Inputs are engine figures only."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping

from app.engine.money import q2, to_decimal

RUPEE = "₹"
LAKH = Decimal(100000)
CRORE = Decimal(10000000)


def _group_indian(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def format_inr(amount: object, paise: str = "auto") -> str:
    """Exact Indian format: 553696 -> '₹5,53,696'; 10873.97 -> '₹10,873.97'; negatives '-₹5,80,000'.

    paise: 'auto' (show only when non-zero), 'always', 'never' (rounded to rupees)."""
    value = q2(amount)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if paise == "never":
        value = value.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    text = format(value, "f")
    whole, _, frac = text.partition(".")
    out = _group_indian(whole)
    if paise == "always" or (paise == "auto" and frac and int(frac) != 0):
        out = f"{out}.{(frac or '00').ljust(2, '0')}"
    return f"{sign}{RUPEE}{out}"


def _one_decimal(value: Decimal) -> str:
    text = format(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), "f")
    return text[:-2] if text.endswith(".0") else text


def format_inr_compact(amount: object) -> str:
    """Compact: ₹5.5L, ₹1.2Cr, ₹45K, ₹900."""
    value = to_decimal(amount)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= CRORE:
        body = f"{_one_decimal(value / CRORE)}Cr"
    elif value >= LAKH:
        body = f"{_one_decimal(value / LAKH)}L"
    elif value >= 1000:
        body = f"{_one_decimal(value / 1000)}K"
    else:
        body = format(value.quantize(Decimal(1), rounding=ROUND_HALF_UP), "f")
    return f"{sign}{RUPEE}{body}"


def format_date(value: date) -> str:
    """'27 Mar 2027'."""
    return f"{value.day} {value.strftime('%b %Y')}"


# ---- §17.1 reason lines -------------------------------------------------------------------

def reason_protected_at_risk(customer: str, expected_day: int, nominal_day: int, payment: str, payment_day: int) -> str:
    return (
        f"{customer} pays near Day {expected_day} instead of Day {nominal_day}, "
        f"so {payment} on Day {payment_day} can't be made."
    )


def reason_statutory(supplier: str, due: date, tax_hit: object) -> str:
    return (
        f"If {supplier} isn't paid by {format_date(due)}, {format_inr(tax_hit)} of tax becomes "
        f"payable for this year, plus interest."
    )


def reason_breach(floor: object, days: int, from_day: int) -> str:
    return f"You stay under your {format_inr(floor)} floor for {days} days from Day {from_day}."


def reason_safe(lowest: object, day: int) -> str:
    return f"Your floor holds; the lowest is {format_inr(lowest)} on Day {day}."


# ---- call scripts ---------------------------------------------------------------------------

def call_script(
    lang: str,
    customer_name: str,
    invoice_ref: str,
    amount: object,
    due: date,
    company_name: str,
    contact_name: str | None = None,
) -> str:
    """Collections call script in English ('en') or Hinglish ('hi')."""
    who = contact_name or customer_name
    amt = format_inr(amount)
    when = format_date(due)
    if lang == "hi":
        return (
            f"Namaste {who} ji, main {company_name} se baat kar raha hoon. "
            f"Invoice {invoice_ref} ka {amt} payment {when} ko due tha. "
            f"Kya aap bata sakte hain payment kab tak release hoga? "
            f"Agar GRN ya koi document pending hai to hum turant bhej dete hain. Dhanyavaad."
        )
    if lang != "en":
        raise ValueError(f"unsupported language {lang!r}")
    return (
        f"Hello {who}, this is {company_name}. I'm calling about invoice {invoice_ref} for {amt}, "
        f"due on {when}. Could you confirm the date the payment will be released? "
        f"If a GRN or any document is pending from our side, we'll send it today. Thank you."
    )


# ---- weekly brief (§14.3) -------------------------------------------------------------------

@dataclass(frozen=True)
class WeeklyBriefNumbers:
    cash_today: Decimal
    buffer_days: Decimal
    lowest_91: Decimal
    lowest_day: int
    receivables_14d: Decimal
    payables_14d: Decimal
    statutory_30d: Decimal
    overdue_receivables: Decimal
    credit_headroom: Decimal


def weekly_brief_lines(numbers: WeeklyBriefNumbers) -> list[str]:
    n = numbers
    return [
        f"Cash today: {format_inr(n.cash_today)}",
        f"True buffer: {n.buffer_days} days",
        f"91-day lowest: {format_inr(n.lowest_91)} on Day {n.lowest_day}",
        f"Receivables due in 14 days: {format_inr(n.receivables_14d)}",
        f"Payables due in 14 days: {format_inr(n.payables_14d)}",
        f"Statutory dues in 30 days: {format_inr(n.statutory_30d)}",
        f"Overdue receivables: {format_inr(n.overdue_receivables)}",
        f"Credit line headroom: {format_inr(n.credit_headroom)}",
    ]


def weekly_brief_text(numbers: WeeklyBriefNumbers, anomaly: str | None = None, org_name: str | None = None) -> str:
    """The eight numbers plus one anomaly, as plain text."""
    header = f"Weekly brief{f' for {org_name}' if org_name else ''}"
    lines = [header, *(f"- {line}" for line in weekly_brief_lines(numbers))]
    lines.append(f"Watch: {anomaly}" if anomaly else "Watch: nothing new this week.")
    return "\n".join(lines)


def brief_numbers_to_dict(numbers: WeeklyBriefNumbers) -> Mapping[str, str | int]:
    return {
        "cash_today": format(q2(numbers.cash_today), "f"),
        "buffer_days": format(numbers.buffer_days, "f"),
        "lowest_91": format(q2(numbers.lowest_91), "f"),
        "lowest_day": numbers.lowest_day,
        "receivables_14d": format(q2(numbers.receivables_14d), "f"),
        "payables_14d": format(q2(numbers.payables_14d), "f"),
        "statutory_30d": format(q2(numbers.statutory_30d), "f"),
        "overdue_receivables": format(q2(numbers.overdue_receivables), "f"),
        "credit_headroom": format(q2(numbers.credit_headroom), "f"),
    }


def reason_negative(payment: str, payment_day: int) -> str:
    """Protected payment at risk with no single shifted inflow to blame."""
    return f"Cash goes below zero on Day {payment_day}, so {payment} on Day {payment_day} can't be made."
