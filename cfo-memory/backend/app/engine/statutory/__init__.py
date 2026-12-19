"""Statutory calculators (spec §8.2, §8.4, §8.5). Pure functions; fail closed (§8.6)."""
from __future__ import annotations

from .gst import blocked_itc_impact, gstr3b_payment_date, rule37_check, sec16_4_cutoff
from .labour import hiring_cost, hiring_events
from .msme_payables import (
    TaxRegime,
    applicability,
    effective_rate,
    form1_penalty,
    msme_interest,
    regime_from_config,
    statutory_due_date,
    tax_hit,
    tax_hit_range,
)

__all__ = [
    "TaxRegime", "applicability", "effective_rate", "form1_penalty", "msme_interest",
    "regime_from_config", "statutory_due_date", "tax_hit", "tax_hit_range",
    "blocked_itc_impact", "gstr3b_payment_date", "rule37_check", "sec16_4_cutoff",
    "hiring_cost", "hiring_events",
]
