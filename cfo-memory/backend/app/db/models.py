"""SQLAlchemy 2.0 models for every table in spec §6 (6.1-6.4)."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

_CENT = Decimal("0.01")


def utcnow() -> datetime:
    """Timezone-aware UTC now."""
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    """Prefixed random string id, e.g. new_id('org') -> 'org_3f9a...'."""
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].rstrip("-")) or "untitled"


def make_decision_id(on_date: date, title_or_slug: str) -> str:
    """'decision-{yyyy}-{mm}-{slug}' (also the Hindsight document_id)."""
    return f"decision-{on_date.year:04d}-{on_date.month:02d}-{slugify(title_or_slug)}"


class MoneyType(TypeDecorator):
    """Numeric(18,2) that always binds and returns Decimal quantised to 0.01 (never float)."""

    impl = Numeric(18, 2, asdecimal=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError("Money columns reject float; use Decimal")
        return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


class RateType(TypeDecorator):
    """Numeric(12,6) rate/ratio column returned as Decimal."""

    impl = Numeric(12, 6, asdecimal=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, float):
            value = str(value)
        return Decimal(str(value))

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return value if isinstance(value, Decimal) else Decimal(str(value))


Money = MoneyType
TZDateTime = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TZDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


def _org_fk() -> Mapped[str]:
    return mapped_column(ForeignKey("orgs.id"), index=True, nullable=False)


# ---------------------------------------------------------------- 6.1 org, people, config


class Org(TimestampMixin, Base):
    __tablename__ = "orgs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("org"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    legal_form: Mapped[str] = mapped_column(String(32), default="company", nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    sector: Mapped[Optional[str]] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    floor_days: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    fixed_monthly_outflow: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    credit_line_limit: Mapped[Optional[Decimal]] = mapped_column(Money)
    credit_line_apr: Mapped[Optional[Decimal]] = mapped_column(RateType)
    tax_regime: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    profile: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    memory_bank_id: Mapped[Optional[str]] = mapped_column(String(128))
    knowledge_bank_id: Mapped[Optional[str]] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("usr"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(254), unique=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)


class Member(TimestampMixin, Base):
    __tablename__ = "members"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_member_org_user"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mem"))
    org_id: Mapped[str] = _org_fk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="viewer", nullable=False)
    access_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)


class Invite(TimestampMixin, Base):
    __tablename__ = "invites"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("invt"))
    org_id: Mapped[str] = _org_fk()
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="viewer", nullable=False)
    access_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    token: Mapped[str] = mapped_column(String(128), unique=True, default=lambda: uuid.uuid4().hex)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    invited_by: Mapped[Optional[str]] = mapped_column(String(64))
    expires_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


class AuthSession(TimestampMixin, Base):
    """Bearer-token session (table `sessions`)."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ses"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    org_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    member_id: Mapped[Optional[str]] = mapped_column(String(64))
    token: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, default=lambda: uuid.uuid4().hex + uuid.uuid4().hex
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


Session = AuthSession  # spec name; prefer AuthSession to avoid clashing with sqlalchemy.orm.Session


class Consent(TimestampMixin, Base):
    __tablename__ = "consents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cns"))
    org_id: Mapped[str] = _org_fk()
    user_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, nullable=False)
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    text_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)


class ConfigValue(TimestampMixin, Base):
    """Effective-dated configuration. org_id NULL = global value."""

    __tablename__ = "config_values"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cfg"))
    org_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    key: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, default=date(2000, 1, 1), nullable=False)
    source: Mapped[str] = mapped_column(String(200), default="default", nullable=False)


# ---------------------------------------------------------------- 6.2 money records, documents


class Counterparty(TimestampMixin, Base):
    __tablename__ = "counterparties"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cp"))
    org_id: Mapped[str] = _org_fk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    aliases: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    tag: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="customer", nullable=False)
    gstin: Mapped[Optional[str]] = mapped_column(String(15))
    mse_category: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    activity: Mapped[str] = mapped_column(String(24), default="unknown", nullable=False)
    udyam_document_id: Mapped[Optional[str]] = mapped_column(String(128))
    written_agreement_days: Mapped[Optional[int]] = mapped_column(Integer)
    do_not_chase: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gst_holdback: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    contact: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("inv"))
    org_id: Mapped[str] = _org_fk()
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(2), nullable=False)  # AR / AP
    counterparty_id: Mapped[str] = mapped_column(ForeignKey("counterparties.id"), index=True, nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    acceptance_date: Mapped[Optional[date]] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    tax: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Money, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    paid_date: Mapped[Optional[date]] = mapped_column(Date)
    priority: Mapped[str] = mapped_column(String(24), default="discretionary", nullable=False)
    documents: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    dispute_status: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    hold_reason: Mapped[Optional[str]] = mapped_column(Text)
    gstr2b_status: Mapped[str] = mapped_column(String(16), default="n_a", nullable=False)
    itc_claimed: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    # Legacy-compat fields (tests/test_memory_and_store.py checks them); prefer dispute_status/priority.
    discretionary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    disputed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dispute_reason: Mapped[Optional[str]] = mapped_column(Text)
    behavioral_delay_days: Mapped[Optional[int]] = mapped_column(Integer)


class CashEvent(TimestampMixin, Base):
    __tablename__ = "cash_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ev"))
    org_id: Mapped[str] = _org_fk()
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)  # signed: + inflow, - outflow
    nominal_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(16), default="other", nullable=False)
    protected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    discretionary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    counterparty_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default="expected", nullable=False)
    landed_date: Mapped[Optional[date]] = mapped_column(Date)
    landed_amount: Mapped[Optional[Decimal]] = mapped_column(Money)
    origin: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    origin_ref: Mapped[Optional[str]] = mapped_column(String(128))
    # Documents an event carries without an invoice yet (a committed order's GRN/PO), read by the
    # projection exactly like Invoice.documents so the committed event lands where it was evaluated.
    documents: Mapped[Optional[list]] = mapped_column(JSON)


class BankLine(TimestampMixin, Base):
    __tablename__ = "bank_lines"
    __table_args__ = (UniqueConstraint("org_id", "external_id", name="uq_bank_line_external"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("bl"))
    org_id: Mapped[str] = _org_fk()
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    balance_after: Mapped[Optional[Decimal]] = mapped_column(Money)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    matched_event_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    source_artifact_id: Mapped[Optional[str]] = mapped_column(String(64))


class Encumbrance(TimestampMixin, Base):
    __tablename__ = "encumbrances"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("enc"))
    org_id: Mapped[str] = _org_fk()
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(200), default="manual", nullable=False)


class SourceArtifact(TimestampMixin, Base):
    __tablename__ = "source_artifacts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("art"))
    org_id: Mapped[str] = _org_fk()
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    filename: Mapped[Optional[str]] = mapped_column(String(255))
    blob_path: Mapped[Optional[str]] = mapped_column(String(512))
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer)
    channel_mode: Mapped[str] = mapped_column(String(8), default="fixture", nullable=False)
    kb_document_id: Mapped[Optional[str]] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="uploaded", nullable=False)
    errors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    uploaded_by: Mapped[Optional[str]] = mapped_column(String(64))


class ReconciliationException(TimestampMixin, Base):
    __tablename__ = "reconciliation_exceptions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rex"))
    org_id: Mapped[str] = _org_fk()
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    ref: Mapped[Optional[str]] = mapped_column(String(128))
    detail: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)


# ---------------------------------------------------------------- 6.3 learning, decisions, actions


class PaymentProfile(TimestampMixin, Base):
    __tablename__ = "payment_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pp"))
    org_id: Mapped[str] = _org_fk()
    counterparty_id: Mapped[str] = mapped_column(ForeignKey("counterparties.id"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    replaces_id: Mapped[Optional[str]] = mapped_column(String(64))
    median_delay_days: Mapped[Optional[Decimal]] = mapped_column(RateType)
    p75_delay_days: Mapped[Optional[Decimal]] = mapped_column(RateType)
    condition_document: Mapped[Optional[str]] = mapped_column(String(64))
    delay_with_document: Mapped[Optional[Decimal]] = mapped_column(RateType)
    delay_without_document: Mapped[Optional[Decimal]] = mapped_column(RateType)
    sample: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    drift: Mapped[Optional[dict]] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(16), default="observed", nullable=False)
    statement: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[str]] = mapped_column(String(16))


class Promise(TimestampMixin, Base):
    __tablename__ = "promises"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("prm"))
    org_id: Mapped[str] = _org_fk()
    counterparty_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    promised_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Optional[Decimal]] = mapped_column(Money)
    source: Mapped[str] = mapped_column(String(16), default="call", nullable=False)
    expires_on: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)


class Decision(TimestampMixin, Base):
    """id = 'decision-{yyyy}-{mm}-{slug}' (see make_decision_id)."""

    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = _org_fk()
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    stakes_level: Mapped[Optional[int]] = mapped_column(Integer)
    counterparty_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    criteria: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evaluation: Mapped[Optional[dict]] = mapped_column(JSON)
    chosen_option_id: Mapped[Optional[str]] = mapped_column(String(64))
    created_by: Mapped[Optional[str]] = mapped_column(String(64))
    committed_by: Mapped[Optional[str]] = mapped_column(String(64))
    committed_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


class DecisionExpectation(TimestampMixin, Base):
    """Immutable once committed."""

    __tablename__ = "decision_expectations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dx"))
    org_id: Mapped[str] = _org_fk()
    decision_id: Mapped[str] = mapped_column(ForeignKey("decisions.id"), index=True, nullable=False)
    thesis: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    alternatives_rejected: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    urgency_context: Mapped[Optional[str]] = mapped_column(Text)
    projected: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    agent_recommendation: Mapped[Optional[str]] = mapped_column(Text)
    review_dates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class DecisionOutcome(TimestampMixin, Base):
    """Append-only."""

    __tablename__ = "decision_outcomes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dout"))
    org_id: Mapped[str] = _org_fk()
    decision_id: Mapped[str] = mapped_column(ForeignKey("decisions.id"), index=True, nullable=False)
    review_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    actuals: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    variances: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    verdict: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(24), default="bank_reconciled", nullable=False)


class ReviewJob(TimestampMixin, Base):
    __tablename__ = "review_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rj"))
    org_id: Mapped[str] = _org_fk()
    decision_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    run_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    lease_until: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text)


class Correction(TimestampMixin, Base):
    __tablename__ = "corrections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cor"))
    org_id: Mapped[str] = _org_fk()
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    by_role: Mapped[str] = mapped_column(String(16), nullable=False)
    by_user_id: Mapped[Optional[str]] = mapped_column(String(64))
    old: Mapped[Optional[dict]] = mapped_column(JSON)
    new: Mapped[Optional[dict]] = mapped_column(JSON)
    reason: Mapped[Optional[str]] = mapped_column(Text)
    hindsight_action: Mapped[Optional[str]] = mapped_column(String(32))


class Action(TimestampMixin, Base):
    __tablename__ = "actions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("act"))
    org_id: Mapped[str] = _org_fk()
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(300))
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    preview: Mapped[Optional[dict]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(200), unique=True)
    ref_type: Mapped[Optional[str]] = mapped_column(String(32))
    ref_id: Mapped[Optional[str]] = mapped_column(String(128))
    created_by: Mapped[Optional[str]] = mapped_column(String(64))
    decided_by: Mapped[Optional[str]] = mapped_column(String(64))
    decided_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    reason: Mapped[Optional[str]] = mapped_column(Text)
    result: Mapped[Optional[dict]] = mapped_column(JSON)
    executed_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


class DeepReview(TimestampMixin, Base):
    __tablename__ = "deep_reviews"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dr"))
    org_id: Mapped[str] = _org_fk()
    decision_id: Mapped[Optional[str]] = mapped_column(String(128), index=True)
    question: Mapped[Optional[str]] = mapped_column(Text)
    level: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    result: Mapped[Optional[dict]] = mapped_column(JSON)
    model: Mapped[Optional[str]] = mapped_column(String(64))
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_until: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    last_error: Mapped[Optional[str]] = mapped_column(Text)


class Plan(TimestampMixin, Base):
    """CA monthly plan (§13.2). status: not_sent / waiting_review / changes_requested / signed_off."""

    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pln"))
    org_id: Mapped[str] = _org_fk()
    month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    title: Mapped[Optional[str]] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(24), default="not_sent", nullable=False)
    items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(String(64))
    sent_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64))
    review_notes: Mapped[Optional[str]] = mapped_column(Text)


class ScheduledOccurrence(TimestampMixin, Base):
    """Demo timeline entry (§15.3), applied once in date order by /clock/advance."""

    __tablename__ = "scheduled_occurrences"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("occ"))
    org_id: Mapped[str] = _org_fk()
    on_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # payment / gstr2b_result / call_result ...
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    applied_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


# ---------------------------------------------------------------- 6.4 memory bookkeeping, feed, audit


class MemoryOutbox(TimestampMixin, Base):
    """Outbox row (§11.5). Python attribute `meta` maps to column `metadata`."""

    __tablename__ = "memory_outbox"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mob"))
    org_id: Mapped[str] = _org_fk()
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    op: Mapped[str] = mapped_column(String(16), nullable=False)
    document_id: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    context: Mapped[Optional[str]] = mapped_column(Text)
    timestamp: Mapped[Optional[str]] = mapped_column(String(40))
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    meta: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    update_mode: Mapped[str] = mapped_column(String(8), default="replace", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    lease_until: Mapped[Optional[datetime]] = mapped_column(TZDateTime)
    operation_id: Mapped[Optional[str]] = mapped_column(String(128))
    memory_unit_count: Mapped[Optional[int]] = mapped_column(Integer)
    last_error: Mapped[Optional[str]] = mapped_column(Text)


class MemoryLink(TimestampMixin, Base):
    __tablename__ = "memory_links"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mlk"))
    org_id: Mapped[str] = _org_fk()
    local_type: Mapped[str] = mapped_column(String(32), nullable=False)
    local_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    bank_id: Mapped[Optional[str]] = mapped_column(String(128))
    document_id: Mapped[Optional[str]] = mapped_column(String(200))
    memory_id: Mapped[Optional[str]] = mapped_column(String(128))
    kb_document_id: Mapped[Optional[str]] = mapped_column(String(200))


class FeedItem(TimestampMixin, Base):
    __tablename__ = "feed_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fd"))
    org_id: Mapped[str] = _org_fk()
    agent: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text)
    ref_type: Mapped[Optional[str]] = mapped_column(String(32))
    ref_id: Mapped[Optional[str]] = mapped_column(String(128))
    occurred_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, nullable=False)


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ntf"))
    org_id: Mapped[str] = _org_fk()
    user_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text)
    ref_type: Mapped[Optional[str]] = mapped_column(String(32))
    ref_id: Mapped[Optional[str]] = mapped_column(String(128))
    read_at: Mapped[Optional[datetime]] = mapped_column(TZDateTime)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    org_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[Optional[str]] = mapped_column(String(32))
    target_id: Mapped[Optional[str]] = mapped_column(String(128))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    data: Mapped[Optional[dict]] = mapped_column(JSON)


class ApprovalAction(TimestampMixin, Base):
    """Legacy approval record kept for the legacy schema test; new code uses Action."""

    __tablename__ = "legacy_approval_actions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("lap"))
    tenant_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    expected_cash_impact: Mapped[Optional[Decimal]] = mapped_column(Money)
    outcome_notes: Mapped[Optional[str]] = mapped_column(Text)


class ChatMessage(TimestampMixin, Base):
    """Async chat (§17.4): status queued / running / done / failed."""

    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("chat"))
    org_id: Mapped[str] = _org_fk()
    user_id: Mapped[Optional[str]] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    answer: Mapped[Optional[dict]] = mapped_column(JSON)
    last_error: Mapped[Optional[str]] = mapped_column(Text)


__all__ = [
    "Base", "new_id", "slugify", "make_decision_id", "utcnow", "MoneyType", "RateType",
    "Org", "User", "Member", "Invite", "AuthSession", "Session", "Consent", "ConfigValue",
    "Counterparty", "Invoice", "CashEvent", "BankLine", "Encumbrance", "SourceArtifact",
    "ReconciliationException", "PaymentProfile", "Promise", "Decision", "DecisionExpectation",
    "DecisionOutcome", "ReviewJob", "Correction", "Action", "DeepReview", "Plan",
    "ScheduledOccurrence", "MemoryOutbox", "MemoryLink", "FeedItem", "Notification",
    "AuditLog", "ChatMessage", "ApprovalAction",
]
