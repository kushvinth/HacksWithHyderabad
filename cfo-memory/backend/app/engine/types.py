"""Engine value types (spec §7.1, §7.4, §7.5, §9.1, §10.2-§10.3). All frozen, all Decimal."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal, Mapping

from .money import q2, to_decimal

Mode = Literal["books", "memory"]
Verdict = Literal["safe", "tight", "unsafe"]


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)


@dataclass(frozen=True)
class EngineEvent:
    """A dated cash movement. amount: + in, - out (q2)."""

    event_id: str
    label: str
    amount: Decimal
    nominal_date: date
    category: str = "other"
    protected: bool = False
    discretionary: bool = False
    counterparty_id: str | None = None
    documents: frozenset[str] = frozenset()
    on_hold: bool = False
    invoice_id: str | None = None

    def __post_init__(self) -> None:
        _set(self, "amount", q2(self.amount))
        if not isinstance(self.documents, frozenset):
            _set(self, "documents", frozenset(self.documents))

    @property
    def is_inflow(self) -> bool:
        return self.amount > 0


@dataclass(frozen=True)
class AppliedProfile:
    """Payment behaviour used by memory mode (§9.1). Delays are whole days after due date."""

    counterparty_id: str
    median_delay_days: int
    p75_delay_days: int | None = None
    condition_document: str | None = None
    delay_with_document: int | None = None
    delay_without_document: int | None = None
    source: str = "observed"  # observed | owner_set | ca_corrected
    profile_id: str | None = None
    confidence: tuple[int, int] | None = None

    def delay_for(self, documents: frozenset[str] | set[str], downside: bool = False) -> int:
        """§9.1: conditional delay if a condition document is set, else median (p75 when downside)."""
        if self.condition_document:
            if self.condition_document in documents and self.delay_with_document is not None:
                return self.delay_with_document
            if self.delay_without_document is not None:
                return self.delay_without_document
        if downside and self.p75_delay_days is not None:
            return self.p75_delay_days
        return self.median_delay_days


@dataclass(frozen=True)
class ProjectionInput:
    """Everything the 91-day projection needs (§7.1). Day 0 = as_of = org.business_date."""

    as_of: date
    opening: Decimal
    floor: Decimal
    horizon_days: int = 91
    events: tuple[EngineEvent, ...] = ()
    profiles: Mapping[str, AppliedProfile] = field(default_factory=dict)
    promises: Mapping[str, date] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _set(self, "opening", q2(self.opening))
        _set(self, "floor", q2(self.floor))
        _set(self, "events", tuple(self.events))
        if self.horizon_days < 1:
            raise ValueError("horizon_days must be >= 1")


@dataclass(frozen=True)
class DayPoint:
    day: int
    date: date
    inflow: Decimal
    outflow: Decimal
    closing: Decimal


@dataclass(frozen=True)
class EventRef:
    """An event as placed by the projection (day/date may be None for unscheduled)."""

    event_id: str
    label: str
    amount: Decimal
    day: int | None
    date: date | None
    category: str = "other"
    counterparty_id: str | None = None
    protected: bool = False


@dataclass(frozen=True)
class Shift:
    """An inflow whose expected date differs from its nominal date, and why."""

    event_id: str
    label: str
    amount: Decimal
    counterparty_id: str | None
    nominal_date: date
    nominal_day: int
    expected_date: date
    expected_day: int
    reason: str  # 'promise' | 'profile'
    source: str  # profile source or 'promise'
    delay_days: int | None = None
    profile_id: str | None = None
    condition_document: str | None = None


@dataclass(frozen=True)
class Projection:
    """Output of cash.project (§7.4)."""

    mode: Mode
    as_of: date
    opening: Decimal
    floor: Decimal
    horizon_days: int
    series: tuple[DayPoint, ...]
    lowest: Decimal
    lowest_day: int
    first_breach_day: int | None
    first_negative_day: int | None
    days_under_floor: int
    protected_at_risk: tuple[EventRef, ...]
    shifted: tuple[Shift, ...]
    held: tuple[EventRef, ...]
    overdue_unscheduled: tuple[EventRef, ...]
    beyond_horizon: tuple[EventRef, ...]
    counted: tuple[EventRef, ...]

    def closing_on(self, day: int) -> Decimal:
        day = max(0, min(day, self.horizon_days))
        return self.series[day].closing

    @property
    def closing(self) -> Decimal:
        return self.series[-1].closing


@dataclass(frozen=True)
class Comparison:
    """Books vs memory (§7.5)."""

    books: Projection
    memory: Projection
    lowest_delta: Decimal  # memory.lowest - books.lowest
    breach_moved: bool
    responsible_shifts: tuple[Shift, ...]


@dataclass(frozen=True)
class WeekBucket:
    week: int
    start_day: int
    end_day: int
    start_date: date
    end_date: date
    inflow: Decimal
    outflow: Decimal
    closing: Decimal


@dataclass(frozen=True)
class StatutoryPayable:
    """An MSE supplier payment the option creates, checked against §8.2."""

    event_id: str
    supplier_id: str | None
    supplier_name: str
    amount: Decimal  # positive base amount
    due_date: date
    status: str = "applies"  # applies | unverified | excluded
    gst_amount: Decimal = Decimal("0")
    itc_claimed: bool = True

    def __post_init__(self) -> None:
        _set(self, "amount", q2(self.amount))
        _set(self, "gst_amount", q2(self.gst_amount))


@dataclass(frozen=True)
class StatutoryExposure:
    kind: str  # 'sec43bh'
    event_id: str
    supplier_name: str
    due_date: date
    due_day: int
    payable_day: int | None  # first day the payment could be made, None if never in horizon
    disallowed: Decimal
    effective_rate: Decimal
    tax_hit: Decimal
    verified: bool = True


@dataclass(frozen=True)
class OptionSpec:
    """An option = events added/removed (replace = remove + add) on top of the base input."""

    option_id: str
    label: str
    kind: str = "custom"
    add: tuple[EngineEvent, ...] = ()
    remove: tuple[str, ...] = ()
    statutory: tuple[StatutoryPayable, ...] = ()
    meta: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DejaVuMatch:
    decision_id: str
    title: str
    month: str
    outcome_summary: str
    citations: tuple[str, ...] = ()


@dataclass(frozen=True)
class OptionResult:
    option_id: str
    label: str
    kind: str
    books: Projection
    memory: Projection
    statutory: tuple[StatutoryExposure, ...]
    verdict: Verdict
    reason: str
    reasons: tuple[str, ...]
    deja_vu: tuple[DejaVuMatch, ...] = ()
    meta: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FaultLine:
    """Minimum advance (as % of the order) for no negative day / for staying above the floor."""

    no_statutory_risk_pct: Decimal | None
    safe_pct: Decimal | None


@dataclass(frozen=True)
class Evaluation:
    options: tuple[OptionResult, ...]
    recommended_id: str | None
    fault_line: FaultLine | None = None

    def get(self, option_id: str) -> OptionResult:
        for option in self.options:
            if option.option_id == option_id:
                return option
        raise KeyError(option_id)


def as_decimal(value: object) -> Decimal:
    """Re-export for callers building rates."""
    return to_decimal(value)
