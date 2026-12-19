"""Cash service: build the engine's ProjectionInput for an org from the DB (spec §7.1, §8.1).

All maths lives in app.engine; this module only reads rows and maps them to engine values.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Mapping, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    BankLine,
    CashEvent,
    Counterparty,
    Encumbrance,
    Invoice,
    Org,
    PaymentProfile,
    Promise,
)
from app.engine import (
    AppliedProfile,
    BufferResult,
    EngineEvent,
    Projection,
    ProjectionInput,
    Shift,
    buffer_days,
    floor_amount,
    q2,
    round_half_up_int,
    to_decimal,
)
from app.engine.buffer import SECTOR_MEDIAN_DAYS
from app.narrator import templates as T

OPEN_EVENT_STATUSES = ("expected", "on_hold")
# Org sectors that map onto the §8.1 median table.
SECTOR_ALIASES = {
    "auto_components": "manufacturing",
    "auto_ancillary": "manufacturing",
    "manufacturer": "manufacturing",
    "restaurant": "restaurants",
    "services": "professional_services",
}


@dataclass(frozen=True)
class OpeningCash:
    amount: Decimal
    source: str  # 'bank' | 'profile'
    as_of: Optional[date]


# ---- opening cash, floor, encumbrances ----------------------------------------------------

def _profile_cash(org: Org) -> Optional[Decimal]:
    profile = org.profile or {}
    for key in ("cash", "opening_cash", "bank_balance"):
        value = profile.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, float):
            value = str(value)
        try:
            return q2(to_decimal(value))
        except (TypeError, ValueError, ArithmeticError):
            continue
    return None


def opening_cash(session: Session, org: Org, *, required: bool = True) -> Optional[OpeningCash]:
    """Latest bank balance on/before business_date, else onboarding cash; fail closed (§8.6)."""
    line = session.scalars(
        select(BankLine)
        .where(
            BankLine.org_id == org.id,
            BankLine.date <= org.business_date,
            BankLine.balance_after.is_not(None),
        )
        .order_by(BankLine.date.desc(), BankLine.created_at.desc(), BankLine.id.desc())
        .limit(1)
    ).first()
    if line is not None:
        return OpeningCash(q2(line.balance_after), "bank", line.date)
    cash = _profile_cash(org)
    if cash is not None:
        return OpeningCash(cash, "profile", None)
    if required:
        raise AppError(
            "opening_balance_missing",
            "No reconciled bank balance yet; add a bank balance or import a statement to forecast.",
            status=422,
            details={"ask": "bank_balance"},
        )
    return None


def org_floor(org: Org) -> Decimal:
    """floor_days x fixed_monthly_outflow / 30 (§8.1)."""
    monthly = org.fixed_monthly_outflow or Decimal("0")
    if monthly <= 0:
        return Decimal("0.00")
    return floor_amount(org.floor_days or 0, monthly)


def current_encumbrances(session: Session, org: Org) -> list[Encumbrance]:
    """Latest encumbrance snapshot per kind, as of business_date."""
    rows = session.scalars(
        select(Encumbrance)
        .where(Encumbrance.org_id == org.id, Encumbrance.as_of <= org.business_date)
        .order_by(Encumbrance.as_of.desc(), Encumbrance.created_at.desc())
    ).all()
    latest: dict[str, Encumbrance] = {}
    for row in rows:
        latest.setdefault(row.kind, row)
    return list(latest.values())


def sector_key(org: Org) -> str:
    sector = (org.sector or "general").lower()
    sector = SECTOR_ALIASES.get(sector, sector)
    return sector if sector in SECTOR_MEDIAN_DAYS else "general"


def org_buffer(session: Session, org: Org) -> tuple[BufferResult, OpeningCash, list[Encumbrance]]:
    """True cash buffer days (§8.1) from reconciled cash and current encumbrances."""
    cash = opening_cash(session, org)
    assert cash is not None
    if not org.fixed_monthly_outflow or org.fixed_monthly_outflow <= 0:
        raise AppError(
            "fixed_outflow_missing", "Set the fixed monthly outflow to compute buffer days.",
            status=422, details={"ask": "fixed_monthly_outflow"},
        )
    encs = current_encumbrances(session, org)
    result = buffer_days(
        cash.amount, org.fixed_monthly_outflow, [e.amount for e in encs],
        floor_days=org.floor_days or 15, sector=sector_key(org),
    )
    return result, cash, encs


# ---- events, profiles, promises -------------------------------------------------------------

def invoice_documents(invoice: Optional[Invoice]) -> frozenset[str]:
    """Invoice.documents may be {'po': True, ...} or ['po', ...]; return the present ones."""
    if invoice is None or not invoice.documents:
        return frozenset()
    docs = invoice.documents
    if isinstance(docs, Mapping):
        return frozenset(str(k) for k, v in docs.items() if v)
    if isinstance(docs, (list, tuple, set)):
        return frozenset(str(d) for d in docs)
    return frozenset()


def open_cash_events(session: Session, org: Org) -> list[CashEvent]:
    return list(session.scalars(
        select(CashEvent)
        .where(CashEvent.org_id == org.id, CashEvent.status.in_(OPEN_EVENT_STATUSES))
        .order_by(CashEvent.nominal_date, CashEvent.id)
    ))


def to_engine_event(event: CashEvent, invoice: Optional[Invoice]) -> EngineEvent:
    protected = bool(event.protected) or bool(invoice and invoice.priority == "statutory_protected")
    discretionary = bool(event.discretionary) or bool(invoice and invoice.discretionary)
    on_hold = event.status == "on_hold" or bool(
        invoice and (invoice.dispute_status in ("on_hold", "disputed"))
    )
    return EngineEvent(
        event_id=event.id,
        label=event.label,
        amount=q2(event.amount),
        nominal_date=event.nominal_date,
        category=event.category or "other",
        protected=protected,
        discretionary=discretionary and not protected,
        counterparty_id=event.counterparty_id or (invoice.counterparty_id if invoice else None),
        documents=invoice_documents(invoice) | frozenset(str(d) for d in (event.documents or ())),
        on_hold=on_hold,
        invoice_id=event.invoice_id,
    )


def _int_days(value: Any) -> Optional[int]:
    if value is None:
        return None
    return round_half_up_int(to_decimal(str(value)))


def _confidence(value: Optional[str]) -> Optional[tuple[int, int]]:
    if not value or "/" not in str(value):
        return None
    a, _, b = str(value).partition("/")
    try:
        return int(a), int(b)
    except ValueError:
        return None


def active_profiles(session: Session, org: Org) -> dict[str, PaymentProfile]:
    rows = session.scalars(
        select(PaymentProfile)
        .where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
        .order_by(PaymentProfile.version.desc(), PaymentProfile.created_at.desc())
    ).all()
    out: dict[str, PaymentProfile] = {}
    for row in rows:
        if row.median_delay_days is None:
            continue
        out.setdefault(row.counterparty_id, row)
    return out


def to_applied_profile(row: PaymentProfile) -> AppliedProfile:
    return AppliedProfile(
        counterparty_id=row.counterparty_id,
        median_delay_days=_int_days(row.median_delay_days) or 0,
        p75_delay_days=_int_days(row.p75_delay_days),
        condition_document=row.condition_document,
        delay_with_document=_int_days(row.delay_with_document),
        delay_without_document=_int_days(row.delay_without_document),
        source=row.source or "observed",
        profile_id=row.id,
        confidence=_confidence(row.confidence),
    )


def open_promises(session: Session, org: Org) -> dict[str, date]:
    """invoice_id -> promised date for open, unexpired promises (latest promise wins)."""
    rows = session.scalars(
        select(Promise)
        .where(Promise.org_id == org.id, Promise.status == "open", Promise.invoice_id.is_not(None))
        .order_by(Promise.created_at)
    ).all()
    out: dict[str, date] = {}
    for row in rows:
        if row.expires_on is not None and row.expires_on < org.business_date:
            continue
        out[row.invoice_id] = row.promised_date  # type: ignore[index]
    return out


def blocked_itc_events(session: Session, org: Org) -> tuple[EngineEvent, ...]:
    """§8.4 Sec 16(2)(aa): ITC missing from GSTR-2B is paid in cash with GSTR-3B (20th of the next month).

    One protected tax outflow per 'missing' AP invoice, on or after Day 0."""
    from app.engine.statutory.gst import gstr3b_payment_date

    out: list[EngineEvent] = []
    for inv in session.scalars(select(Invoice).where(
            Invoice.org_id == org.id, Invoice.direction == "AP", Invoice.gstr2b_status == "missing")):
        itc = q2(inv.itc_claimed if inv.itc_claimed and inv.itc_claimed > 0 else (inv.tax or Decimal("0")))
        if itc <= 0:
            continue
        pay_on = gstr3b_payment_date(inv.issue_date)
        if pay_on < org.business_date:
            continue
        out.append(EngineEvent(
            event_id=f"itc-blocked-{inv.id}", label=f"GST on blocked ITC ({inv.number})", amount=-itc,
            nominal_date=pay_on, category="tax", protected=True, counterparty_id=inv.counterparty_id,
        ))
    return tuple(out)


def build_projection_input(
    session: Session,
    org: Org,
    *,
    horizon_days: int = 91,
    extra_events: Iterable[EngineEvent] = (),
) -> ProjectionInput:
    """ProjectionInput for the org at its business date (Day 0)."""
    cash = opening_cash(session, org)
    assert cash is not None
    extra_events = tuple(extra_events) + blocked_itc_events(session, org)
    rows = open_cash_events(session, org)
    invoice_ids = {r.invoice_id for r in rows if r.invoice_id}
    invoices: dict[str, Invoice] = {}
    if invoice_ids:
        invoices = {i.id: i for i in session.scalars(select(Invoice).where(Invoice.id.in_(invoice_ids)))}
    events = [to_engine_event(r, invoices.get(r.invoice_id or "")) for r in rows]
    events.extend(extra_events)
    profiles = {cp: to_applied_profile(p) for cp, p in active_profiles(session, org).items()}
    return ProjectionInput(
        as_of=org.business_date,
        opening=cash.amount,
        floor=org_floor(org),
        horizon_days=horizon_days,
        events=tuple(events),
        profiles=profiles,
        promises=open_promises(session, org),
    )


def counterparty_names(session: Session, org: Org) -> dict[str, str]:
    return {
        cp.id: cp.name
        for cp in session.scalars(select(Counterparty).where(Counterparty.org_id == org.id))
    }


# ---- narration -------------------------------------------------------------------------------

def projection_reason(projection: Projection, names: Mapping[str, str]) -> str:
    """One deterministic reason line for a projection (§17.1 templates only)."""
    if projection.protected_at_risk:
        risk = projection.protected_at_risk[0]
        late = [
            s for s in projection.shifted
            if s.amount > 0 and s.expected_day > s.nominal_day and s.expected_day > (risk.day or 0)
        ]
        if late:
            shift = max(late, key=lambda s: s.amount)
            customer = names.get(shift.counterparty_id or "", shift.label)
            return T.reason_protected_at_risk(customer, shift.expected_day, shift.nominal_day,
                                              risk.label, risk.day or 0)
        return T.reason_negative(risk.label, risk.day or 0)
    if projection.first_breach_day is not None:
        return T.reason_breach(projection.floor, projection.days_under_floor, projection.first_breach_day)
    return T.reason_safe(projection.lowest, projection.lowest_day)


# ---- serialisation ---------------------------------------------------------------------------

def _m(x: Decimal) -> str:
    return format(q2(x), "f")


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def event_ref_dict(ref: Any) -> dict[str, Any]:
    return {
        "event_id": ref.event_id,
        "label": ref.label,
        "amount": _m(ref.amount),
        "day": ref.day,
        "date": _iso(ref.date),
        "category": ref.category,
        "counterparty_id": ref.counterparty_id,
        "protected": ref.protected,
    }


def shift_dict(shift: Shift, names: Mapping[str, str] | None = None) -> dict[str, Any]:
    names = names or {}
    return {
        "event_id": shift.event_id,
        "label": shift.label,
        "amount": _m(shift.amount),
        "counterparty_id": shift.counterparty_id,
        "counterparty_name": names.get(shift.counterparty_id or ""),
        "nominal_date": _iso(shift.nominal_date),
        "nominal_day": shift.nominal_day,
        "expected_date": _iso(shift.expected_date),
        "expected_day": shift.expected_day,
        "reason": shift.reason,
        "source": shift.source,
        "delay_days": shift.delay_days,
        "profile_id": shift.profile_id,
        "condition_document": shift.condition_document,
    }


def projection_summary(projection: Projection) -> dict[str, Any]:
    return {
        "lowest": _m(projection.lowest),
        "lowest_day": projection.lowest_day,
        "lowest_date": _iso(projection.series[projection.lowest_day].date),
        "first_breach_day": projection.first_breach_day,
        "first_negative_day": projection.first_negative_day,
        "days_under_floor": projection.days_under_floor,
        "closing": _m(projection.closing),
    }


def projection_dict(
    projection: Projection, names: Mapping[str, str] | None = None, *, include_series: bool = True
) -> dict[str, Any]:
    names = names or {}
    out: dict[str, Any] = {
        "mode": projection.mode,
        "as_of": _iso(projection.as_of),
        "horizon_days": projection.horizon_days,
        "opening": _m(projection.opening),
        "floor": _m(projection.floor),
        **projection_summary(projection),
        "protected_at_risk": [event_ref_dict(r) for r in projection.protected_at_risk],
        "shifted": [shift_dict(s, names) for s in projection.shifted],
        "held": [event_ref_dict(r) for r in projection.held],
        "overdue_unscheduled": [event_ref_dict(r) for r in projection.overdue_unscheduled],
        "beyond_horizon": [event_ref_dict(r) for r in projection.beyond_horizon],
        "reason": projection_reason(projection, names),
    }
    if include_series:
        out["series"] = [
            {
                "day": p.day,
                "date": _iso(p.date),
                "inflow": _m(p.inflow),
                "outflow": _m(p.outflow),
                "closing": _m(p.closing),
            }
            for p in projection.series
        ]
    return out


def buffer_dict(result: BufferResult, cash: OpeningCash, encs: list[Encumbrance]) -> dict[str, Any]:
    return {
        "reconciled_cash": _m(result.reconciled_cash),
        "cash_source": cash.source,
        "cash_as_of": _iso(cash.as_of),
        "encumbered": _m(result.encumbered),
        "encumbrances": [
            {"id": e.id, "kind": e.kind, "amount": _m(e.amount), "as_of": _iso(e.as_of), "source": e.source}
            for e in encs
        ],
        "unencumbered": _m(result.unencumbered),
        "deficit": _m(result.deficit),
        "daily_fixed": _m(result.daily_fixed),
        "buffer_days": format(result.buffer_days, "f"),
        "floor_days": result.floor_days,
        "floor": _m(result.floor),
        "sector": result.sector,
        "sector_median_days": result.sector_median_days,
        "inputs": dict(result.inputs),
    }
