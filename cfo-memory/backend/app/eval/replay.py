"""Tier-1 chronological replay (§22).

A fixed-seed generator produces 12 months of AR invoices for 6 customers with hidden behaviours
(two of them change mid-year, one pays late only without a signed GRN). At each invoice's due date
every policy predicts the payment delay using only payments that had landed before that date; then
the truth is revealed. Nothing about the expected result is hardcoded: the metrics are measured.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Optional, Sequence

from app.engine.money import q2
from app.engine.profiles import PaidInvoice, derive_profile, detect_drift_from_payments

DEFAULT_SEED = 20270205
START = date(2026, 4, 1)
LATE_DAYS = 7  # a payment >= 7 days late is a "late event" worth warning about
ADAPT_TOLERANCE = 5


@dataclass(frozen=True)
class Customer:
    tag: str
    terms: int
    base_delay: int
    noise: int
    changed_delay: Optional[int] = None  # behaviour after change_on
    change_on: Optional[date] = None
    grn_dependent: bool = False  # pays on time with a signed GRN, late without


@dataclass(frozen=True)
class GenInvoice:
    invoice_id: str
    customer: str
    issue_date: date
    due_date: date
    paid_date: date
    documents: frozenset[str]

    @property
    def delay(self) -> int:
        return max(0, (self.paid_date - self.due_date).days)


@dataclass
class PolicyStats:
    errors: list[int] = field(default_factory=list)
    warned: int = 0
    late_events: int = 0
    false_alarms: int = 0
    adapt_days: list[Optional[int]] = field(default_factory=list)

    def to_dict(self) -> dict:
        n = len(self.errors)
        mae = q2(Decimal(sum(self.errors)) / Decimal(n)) if n else None
        adapted = [d for d in self.adapt_days if d is not None]
        return {
            "predictions": n,
            "mae_days": str(mae) if mae is not None else None,
            "late_events": self.late_events,
            "warned_7d_ahead": self.warned,
            "false_alarms": self.false_alarms,
            "days_to_adapt": self.adapt_days,
            "mean_days_to_adapt": str(q2(Decimal(sum(adapted)) / len(adapted))) if adapted else None,
            "never_adapted": sum(1 for d in self.adapt_days if d is None),
        }


def make_customers(rng: random.Random) -> list[Customer]:
    """Six customers with hidden behaviours; two change mid-year (dates drawn from the seed)."""
    mid = START + timedelta(days=150 + rng.randint(0, 40))
    mid2 = START + timedelta(days=170 + rng.randint(0, 40))
    return [
        Customer("metro-auto", 45, 33, 3, changed_delay=0, change_on=mid),        # improves (ERP payables)
        Customer("orbit-motors", 30, 2, 2),
        Customer("delta-castings", 60, 12, 4),
        Customer("sunrise-oem", 45, 5, 2, changed_delay=28, change_on=mid2),     # drifts late
        Customer("nova-engg", 30, 0, 1, grn_dependent=True),
        Customer("hdfc-fleet", 30, 20, 5),
    ]


def generate(seed: int = DEFAULT_SEED, months: int = 12) -> tuple[list[Customer], list[GenInvoice]]:
    rng = random.Random(seed)
    customers = make_customers(rng)
    end = START + timedelta(days=30 * months)
    invoices: list[GenInvoice] = []
    seq = 0
    for c in customers:
        d = START + timedelta(days=rng.randint(0, 10))
        while d < end:
            seq += 1
            due = d + timedelta(days=c.terms)
            docs = {"po"}
            if rng.random() < 0.6:
                docs.add("grn_signed")
            behaviour = c.base_delay
            if c.change_on is not None and due >= c.change_on and c.changed_delay is not None:
                behaviour = c.changed_delay
            if c.grn_dependent:
                behaviour = 0 if "grn_signed" in docs else 21
            delay = max(0, behaviour + rng.randint(-c.noise, c.noise))
            invoices.append(GenInvoice(f"g{seq:04d}", c.tag, d, due, due + timedelta(days=delay), frozenset(docs)))
            d += timedelta(days=rng.randint(14, 24))
    invoices.sort(key=lambda i: (i.due_date, i.invoice_id))
    return customers, invoices


# --------------------------------------------------------------------------- policies
Predictor = Callable[[GenInvoice, Sequence[GenInvoice]], int]


def policy_books(inv: GenInvoice, known: Sequence[GenInvoice]) -> int:
    """(A) books: the customer pays on the due date."""
    return 0


def policy_recent_text(inv: GenInvoice, known: Sequence[GenInvoice]) -> int:
    """(B) recent-text: the customer's last observed delay; no conditions, no versioning."""
    if not known:
        return 0
    last = max(known, key=lambda k: (k.paid_date, k.invoice_id))
    return last.delay


def policy_cfo_memory(inv: GenInvoice, known: Sequence[GenInvoice]) -> int:
    """(C) CFO-Memory: engine-derived conditional profile; a flagged drift re-bases on the newest window."""
    payments = [PaidInvoice(k.invoice_id, k.due_date, k.paid_date, k.documents) for k in known]
    drift = detect_drift_from_payments(payments)
    if drift.flagged and drift.new_median is not None:
        recent = sorted(payments, key=lambda p: (p.paid_date, p.invoice_id))[-3:]
        prof = derive_profile(inv.customer, recent)
    else:
        prof = derive_profile(inv.customer, payments)
    if prof is None:
        return policy_recent_text(inv, known)
    applied = prof.to_applied()
    return int(applied.delay_for(inv.documents))


POLICIES: dict[str, Predictor] = {
    "books": policy_books,
    "recent_text": policy_recent_text,
    "cfo_memory": policy_cfo_memory,
}


def run_replay(seed: int = DEFAULT_SEED, months: int = 12) -> dict:
    customers, invoices = generate(seed, months)
    stats = {name: PolicyStats() for name in POLICIES}
    # per policy, per changed customer: first due date after the change at which the error is within tolerance
    adapted: dict[str, dict[str, Optional[int]]] = {name: {} for name in POLICIES}
    changed = {c.tag: c for c in customers if c.change_on is not None}
    for inv in invoices:
        known = [k for k in invoices if k.customer == inv.customer and k.paid_date < inv.due_date]
        late = inv.delay >= LATE_DAYS
        for name, fn in POLICIES.items():
            pred = fn(inv, known)
            st = stats[name]
            st.errors.append(abs(pred - inv.delay))
            predicted_late = pred >= LATE_DAYS
            if late:
                st.late_events += 1
                if predicted_late:
                    st.warned += 1  # predicted at the due date, i.e. >= 7 days before the late payment
            elif predicted_late:
                st.false_alarms += 1
            c = changed.get(inv.customer)
            if c is not None and inv.due_date >= c.change_on and inv.customer not in adapted[name]:
                if abs(pred - inv.delay) <= ADAPT_TOLERANCE:
                    adapted[name][inv.customer] = (inv.due_date - c.change_on).days
    for name in POLICIES:
        stats[name].adapt_days = [adapted[name].get(tag) for tag in sorted(changed)]
    report = {name: st.to_dict() for name, st in stats.items()}
    return {
        "seed": seed,
        "months": months,
        "customers": len(customers),
        "changed_customers": sorted(changed),
        "invoices": len(invoices),
        "policies": report,
        "notes": "Predictions use only payments that landed before each invoice's due date.",
    }
