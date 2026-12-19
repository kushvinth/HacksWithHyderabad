"""Pure deterministic cash engine (spec §7-§10). No DB, no network, no FastAPI.

Public API:
    project(inp, mode='memory'|'books') -> Projection        §7.3-7.4
    compare(inp) -> Comparison                                §7.5
    weekly(projection) -> tuple[WeekBucket, ...]             §7.5
    evaluate_options(inp, options, regime=...) -> Evaluation  §10.3
    credit_order_options / purchase_options / discount_options / supplier_stretch_options /
    early_pay_options / hire_options                          §10.2
    derive_profile / detect_drift                             §9
    buffer_days / runway_months / evaluate_arbitrage          §8.1, §8.3
"""
from __future__ import annotations

from .arbitrage import ArbitrageResult, evaluate_arbitrage, implied_apr
from .buffer import BufferResult, Runway, buffer_days, buffer_days_impact, daily_fixed_outflow, floor_amount, runway_months
from .cash import apply_option, compare, counted_total, day_of, expected_date, project
from .errors import EngineError, not_implemented
from .money import CENT, ZERO, money_str, pct2, q1, q2, round_half_up_int, to_decimal
from .profiles import DerivedProfile, DriftResult, PaidInvoice, derive_profile, detect_drift, detect_drift_from_payments, pick_profile
from .rollup import weekly
from .scenarios import (
    PastDecision,
    advance_fault_line,
    credit_order_options,
    discount_options,
    early_pay_options,
    evaluate_option,
    evaluate_options,
    hire_options,
    largest_shifted_inflow,
    match_deja_vu,
    purchase_options,
    recommend,
    statutory_exposures,
    supplier_stretch_options,
)
from .statutory.msme_payables import LEGACY, SEC115BAA, TaxRegime, regime_from_config
from .types import (
    AppliedProfile,
    Comparison,
    DayPoint,
    DejaVuMatch,
    EngineEvent,
    Evaluation,
    EventRef,
    FaultLine,
    OptionResult,
    OptionSpec,
    Projection,
    ProjectionInput,
    Shift,
    StatutoryExposure,
    StatutoryPayable,
    WeekBucket,
)

__all__ = [name for name in dir() if not name.startswith("_")]
