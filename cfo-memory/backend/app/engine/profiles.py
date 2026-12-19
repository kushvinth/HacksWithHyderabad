"""Payment profiles and drift radar (spec §9.2, §9.3). Derived from reconciled payments only."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from .money import round_half_up_int
from .types import AppliedProfile

CONDITION_DOCUMENTS = ("grn_signed", "po")
MAX_SAMPLE = 12
MATCH_TOLERANCE_DAYS = 5
CONDITION_GAP_DAYS = 7
DRIFT_DAYS = 10


@dataclass(frozen=True)
class PaidInvoice:
    invoice_id: str
    due_date: date
    paid_date: date
    documents: frozenset[str] = frozenset()

    @property
    def delay(self) -> int:
        return max(0, (self.paid_date - self.due_date).days)


@dataclass(frozen=True)
class DerivedProfile:
    counterparty_id: str
    median_delay_days: int
    p75_delay_days: int
    condition_document: str | None
    delay_with_document: int | None
    delay_without_document: int | None
    confidence_matching: int
    confidence_total: int
    sample_invoice_ids: tuple[str, ...]

    @property
    def confidence(self) -> Decimal:
        return Decimal(self.confidence_matching) / Decimal(self.confidence_total)

    def to_applied(self, source: str = "observed", profile_id: str | None = None) -> AppliedProfile:
        return AppliedProfile(
            counterparty_id=self.counterparty_id, median_delay_days=self.median_delay_days,
            p75_delay_days=self.p75_delay_days, condition_document=self.condition_document,
            delay_with_document=self.delay_with_document,
            delay_without_document=self.delay_without_document, source=source,
            profile_id=profile_id, confidence=(self.confidence_matching, self.confidence_total),
        )


def median(values: Sequence[int | Decimal]) -> Decimal:
    ordered = sorted(Decimal(v) for v in values)
    n = len(ordered)
    if n == 0:
        raise ValueError("median of empty sequence")
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def percentile(values: Sequence[int | Decimal], pct: Decimal) -> Decimal:
    """Linear-interpolated percentile (numpy default)."""
    ordered = sorted(Decimal(v) for v in values)
    if not ordered:
        raise ValueError("percentile of empty sequence")
    pos = (len(ordered) - 1) * pct
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def derive_profile(counterparty_id: str, payments: Sequence[PaidInvoice]) -> DerivedProfile | None:
    """§9.2: newest 12 paid invoices; conditional rule first, else median/p75. None if < 2."""
    sample = sorted(payments, key=lambda p: (p.paid_date, p.invoice_id), reverse=True)[:MAX_SAMPLE]
    if len(sample) < 2:
        return None
    delays = [p.delay for p in sample]
    med = round_half_up_int(median(delays))
    p75 = round_half_up_int(percentile(delays, Decimal("0.75")))
    for doc in CONDITION_DOCUMENTS:
        with_doc = [p.delay for p in sample if doc in p.documents]
        without = [p.delay for p in sample if doc not in p.documents]
        if len(with_doc) >= 2 and len(without) >= 2:
            d_with = round_half_up_int(median(with_doc))
            d_without = round_half_up_int(median(without))
            if abs(d_with - d_without) >= CONDITION_GAP_DAYS:
                matching = sum(
                    1 for p in sample
                    if abs(p.delay - (d_with if doc in p.documents else d_without)) <= MATCH_TOLERANCE_DAYS
                )
                return DerivedProfile(
                    counterparty_id, med, p75, doc, d_with, d_without, matching, len(sample),
                    tuple(p.invoice_id for p in sample),
                )
    matching = sum(1 for d in delays if abs(d - med) <= MATCH_TOLERANCE_DAYS)
    return DerivedProfile(
        counterparty_id, med, p75, None, None, None, matching, len(sample),
        tuple(p.invoice_id for p in sample),
    )


@dataclass(frozen=True)
class DriftResult:
    kind: str | None  # 'drift' | 'improved' | None
    old_median: int | None
    new_median: int | None
    old_window: tuple[int, ...]
    new_window: tuple[int, ...]

    @property
    def flagged(self) -> bool:
        return self.kind is not None


def detect_drift(delays_oldest_first: Sequence[int]) -> DriftResult:
    """§9.3: median of last 3 vs median of the previous up-to-6; >= 10 days apart flags drift."""
    delays = list(delays_oldest_first)
    if len(delays) < 4:
        return DriftResult(None, None, None, tuple(), tuple(delays[-3:]))
    new_window = tuple(delays[-3:])
    old_window = tuple(delays[:-3][-6:])
    old_med = round_half_up_int(median(old_window))
    new_med = round_half_up_int(median(new_window))
    kind: str | None = None
    if new_med - old_med >= DRIFT_DAYS:
        kind = "drift"
    elif old_med - new_med >= DRIFT_DAYS:
        kind = "improved"
    return DriftResult(kind, old_med, new_med, old_window, new_window)


def detect_drift_from_payments(payments: Sequence[PaidInvoice]) -> DriftResult:
    """Drift over reconciled payments ordered by paid date."""
    ordered = sorted(payments, key=lambda p: (p.paid_date, p.invoice_id))
    return detect_drift([p.delay for p in ordered])


def pick_profile(
    observed: AppliedProfile | None,
    owner_set: AppliedProfile | None = None,
    ca_corrected: AppliedProfile | None = None,
) -> AppliedProfile | None:
    """Precedence (promises handled per invoice by the engine): ca_corrected > owner_set > observed."""
    return ca_corrected or owner_set or observed
