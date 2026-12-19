"""Read-side cash snapshot shared by the team screens (home, agents, brief, alerts, plans).

Reuses app.services.cash (opening cash, encumbrances, projection input) and
app.services.statutory (MSE payables, alerts); this module only assembles them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import CashEvent, Org
from app.engine import BufferResult, Projection, ProjectionInput, ZERO, buffer_days, project, q2
from app.services import cash as cash_svc
from app.services import statutory as stat_svc

ALERT_SEVERITIES = ("critical", "warning")


@dataclass(frozen=True)
class CashSnapshot:
    as_of: date
    cash_today: Decimal
    cash_source: str
    encumbered: Decimal
    floor: Decimal
    buffer: Optional[BufferResult]
    inp: ProjectionInput
    memory: Projection
    books: Projection


def snapshot(session: Session, org: Org, horizon_days: int = 91) -> CashSnapshot:
    """Cash today, buffer (§8.1), floor and both 91-day projections.

    Raises AppError('opening_balance_missing', 422) when there is no reconciled cash (§8.6 fail closed).
    """
    cash = cash_svc.opening_cash(session, org)
    assert cash is not None
    encs = cash_svc.current_encumbrances(session, org)
    encumbered = q2(sum((e.amount for e in encs), ZERO))
    buffer: Optional[BufferResult] = None
    if org.fixed_monthly_outflow and org.fixed_monthly_outflow > 0:
        buffer = buffer_days(
            cash.amount, org.fixed_monthly_outflow, [e.amount for e in encs],
            floor_days=org.floor_days or 15, sector=cash_svc.sector_key(org),
        )
    inp = cash_svc.build_projection_input(session, org, horizon_days=horizon_days)
    return CashSnapshot(
        as_of=org.business_date,
        cash_today=cash.amount,
        cash_source=cash.source,
        encumbered=encumbered,
        floor=inp.floor,
        buffer=buffer,
        inp=inp,
        memory=project(inp, "memory"),
        books=project(inp, "books"),
    )


def try_snapshot(session: Session, org: Org) -> tuple[Optional[CashSnapshot], Optional[AppError]]:
    """snapshot() that returns the fail-closed AppError instead of raising it."""
    try:
        return snapshot(session, org), None
    except AppError as exc:
        return None, exc


def open_statutory_alerts(session: Session, org: Org) -> list[dict[str, Any]]:
    """Warning/critical statutory alerts from the statutory service (MSE cliffs, GST, Rule 37)."""
    items = stat_svc.statutory_alerts(session, org).get("items", [])
    return [a for a in items if a.get("severity") in ALERT_SEVERITIES]


def statutory_upcoming(session: Session, org: Org, days: int = 30) -> list[dict[str, Any]]:
    """Statutory outflows due within `days`: MSE supplier dues (§8.2 due dates) and tax events.

    Each item: {event_id, kind ('msme_due'|'tax_due'), label, counterparty_id, supplier, amount (>0),
    due_date, due_day}. Overdue MSE dues (due before Day 0) are included as they are still owed.
    """
    end = org.business_date + timedelta(days=days)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for payable, cp, _invoice, event in stat_svc.mse_payables(session, org):
        if payable.due_date > end:
            continue
        seen.add(event.id)
        out.append({
            "event_id": event.id, "kind": "msme_due", "label": event.label, "counterparty_id": cp.id,
            "supplier": cp.name, "amount": q2(abs(payable.amount)), "due_date": payable.due_date,
            "due_day": (payable.due_date - org.business_date).days,
        })
    taxes = session.scalars(
        select(CashEvent).where(
            CashEvent.org_id == org.id, CashEvent.status == "expected", CashEvent.category == "tax",
            CashEvent.amount < 0, CashEvent.nominal_date <= end,
        )
    )
    for e in taxes:
        if e.id in seen:
            continue
        out.append({
            "event_id": e.id, "kind": "tax_due", "label": e.label, "counterparty_id": e.counterparty_id,
            "supplier": None, "amount": q2(-e.amount), "due_date": e.nominal_date,
            "due_day": (e.nominal_date - org.business_date).days,
        })
    out.sort(key=lambda i: (i["due_date"], i["event_id"]))
    return out
