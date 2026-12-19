"""MSME payables shield: Sec 43B(h) / Sec 37(2)(g) (spec §8.2, T4.1).

Due date: acceptance + min(agreement_days, 45) with a written agreement, else + 15.
Year-end tax hit = q2(disallowed x base x (1+surcharge) x (1+cess)).
Interest = q2(P x ((1 + 3 x bank_rate / 12)^(overdue_days/30) - 1)) — flagged for CA validation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Mapping

from ..errors import EngineError
from ..money import ZERO, q2, to_decimal

COVERED_CATEGORIES = {"micro", "small"}
COVERED_ACTIVITIES = {"manufacturer", "service_provider"}


@dataclass(frozen=True)
class TaxRegime:
    name: str
    base: Decimal
    surcharge: Decimal
    cess: Decimal

    @property
    def rate(self) -> Decimal:
        return effective_rate(self.base, self.surcharge, self.cess)


SEC115BAA = TaxRegime("sec115baa", Decimal("0.22"), Decimal("0.10"), Decimal("0.04"))
LEGACY = TaxRegime("legacy", Decimal("0.30"), Decimal("0"), Decimal("0.04"))
REGIMES = {"sec115baa": SEC115BAA, "legacy": LEGACY}


def regime_from_config(name: str | None, config: Mapping[str, object] | None = None) -> TaxRegime | None:
    """Build a regime from config values {'base','surcharge','cess'}; None when unknown (§8.6)."""
    if not name:
        return None
    if config:
        return TaxRegime(
            name, to_decimal(str(config["base"])), to_decimal(str(config["surcharge"])),
            to_decimal(str(config["cess"])),
        )
    return REGIMES.get(name)


def applicability(mse_category: str | None, activity: str | None) -> str:
    """'applies' | 'excluded' | 'unverified' (unknown classification never means 'no risk')."""
    if not mse_category or not activity:
        return "unverified"
    category = mse_category.lower()
    act = activity.lower()
    if category in {"unknown", "unverified"} or act in {"unknown", "unverified"}:
        return "unverified"
    if category in COVERED_CATEGORIES and act in COVERED_ACTIVITIES:
        return "applies"
    return "excluded"


def statutory_due_date(acceptance_date: date, written_agreement_days: int | None = None) -> date:
    """acceptance + min(agreement, 45) with a written agreement, else acceptance + 15."""
    if written_agreement_days is None:
        return acceptance_date + timedelta(days=15)
    return acceptance_date + timedelta(days=min(int(written_agreement_days), 45))


def effective_rate(base: object, surcharge: object, cess: object) -> Decimal:
    """base x (1 + surcharge) x (1 + cess). 115BAA: 0.25168; legacy: 0.312."""
    with localcontext() as ctx:
        ctx.prec = 34
        return to_decimal(base) * (1 + to_decimal(surcharge)) * (1 + to_decimal(cess))


def disallowed_amount(base_amount: object, gst_amount: object = ZERO, itc_claimed: bool = True) -> Decimal:
    """Unpaid base, plus GST when ITC was not claimed."""
    total = to_decimal(base_amount)
    if not itc_claimed:
        total += to_decimal(gst_amount)
    return q2(total)


def tax_hit(disallowed: object, regime: TaxRegime) -> Decimal:
    """q2(disallowed x effective rate)."""
    return q2(to_decimal(disallowed) * regime.rate)


def tax_hit_range(disallowed: object) -> tuple[Decimal, Decimal]:
    """Tax regime unknown: show the 25.168%-31.2% range (§8.6)."""
    return tax_hit(disallowed, SEC115BAA), tax_hit(disallowed, LEGACY)


def fiscal_year_end(on: date) -> date:
    """31 March closing the Indian financial year containing `on`."""
    return date(on.year if on.month <= 3 else on.year + 1, 3, 31)


def msme_interest(principal: object, overdue_days: int, rbi_bank_rate: object = Decimal("0.055")) -> Decimal:
    """Compound interest at 3 x bank rate, monthly rests, from the day after the due date."""
    if overdue_days <= 0:
        return ZERO
    with localcontext() as ctx:
        ctx.prec = 34
        annual = 3 * to_decimal(rbi_bank_rate)
        factor = (1 + annual / 12) ** (Decimal(overdue_days) / Decimal(30))
        return q2(to_decimal(principal) * (factor - 1))


def form1_penalty(delay_days: int) -> Decimal:
    """MCA MSME Form 1: min(3,00,000, 20,000 + 1,000 x delay_days), per company and per officer."""
    if delay_days <= 0:
        return ZERO
    return q2(min(Decimal(300000), Decimal(20000) + Decimal(1000) * delay_days))


def require_regime(regime: TaxRegime | None) -> TaxRegime:
    """Fail closed when the regime is unknown."""
    if regime is None:
        raise EngineError("tax_regime_unknown", "Tax regime unknown; show the 25.168%-31.2% range and ask")
    return regime
