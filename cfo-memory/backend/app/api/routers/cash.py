"""Cash routes (spec §7.4, §8.1, §19): forecast, compare, weekly roll-up, buffer days."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.db.models import Member, Org
from app.engine import compare, project, weekly
from app.memory.port import MemoryPort
from app.services import cash as cash_svc
from app.services.common import audit, memory_status

router = APIRouter(tags=["cash"])

Horizon = Query(91, ge=7, le=365, description="Horizon in days (Day 0 = business date)")


def _status(session: Session, org: Org, memory: MemoryPort) -> str:
    return memory_status(session, org, memory)


@router.get("/orgs/{org_id}/cash/forecast")
def cash_forecast(
    days: int = Horizon,
    mode: Literal["books", "memory"] = Query("memory"),
    series: bool = Query(True, description="Include the day-by-day series"),
    downside: bool = Query(False, description="Use p75 delays instead of medians (memory mode)"),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    inp = cash_svc.build_projection_input(session, org, horizon_days=days)
    projection = project(inp, mode, downside=downside)
    names = cash_svc.counterparty_names(session, org)
    out = cash_svc.projection_dict(projection, names, include_series=series)
    out["downside"] = downside
    out["memory_status"] = _status(session, org, memory)
    return out


@router.get("/orgs/{org_id}/cash/compare")
def cash_compare(
    days: int = Horizon,
    series: bool = Query(False, description="Include both day-by-day series"),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    inp = cash_svc.build_projection_input(session, org, horizon_days=days)
    cmp = compare(inp)
    names = cash_svc.counterparty_names(session, org)
    return {
        "as_of": org.business_date.isoformat(),
        "horizon_days": days,
        "books": cash_svc.projection_dict(cmp.books, names, include_series=series),
        "memory": cash_svc.projection_dict(cmp.memory, names, include_series=series),
        "difference": {
            "lowest_delta": format(cmp.lowest_delta, "f"),
            "breach_moved": cmp.breach_moved,
            "books_first_breach_day": cmp.books.first_breach_day,
            "memory_first_breach_day": cmp.memory.first_breach_day,
            "responsible_shifts": [cash_svc.shift_dict(s, names) for s in cmp.responsible_shifts],
        },
        "memory_status": _status(session, org, memory),
    }


@router.get("/orgs/{org_id}/cash/weekly")
def cash_weekly(
    mode: Literal["books", "memory"] = Query("memory"),
    weeks: int = Query(13, ge=1, le=52),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    inp = cash_svc.build_projection_input(session, org, horizon_days=max(91, weeks * 7))
    projection = project(inp, mode)
    buckets = weekly(projection, weeks=weeks)
    return {
        "mode": mode,
        "as_of": org.business_date.isoformat(),
        "opening": format(projection.opening, "f"),
        "floor": format(projection.floor, "f"),
        "weeks": [
            {
                "week": b.week,
                "start_day": b.start_day,
                "end_day": b.end_day,
                "start_date": b.start_date.isoformat(),
                "end_date": b.end_date.isoformat(),
                "inflow": format(b.inflow, "f"),
                "outflow": format(b.outflow, "f"),
                "closing": format(b.closing, "f"),
                "below_floor": b.closing < projection.floor,
            }
            for b in buckets
        ],
        "memory_status": _status(session, org, memory),
    }


@router.get("/orgs/{org_id}/cash/buffer")
def cash_buffer(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    result, cash, encs = cash_svc.org_buffer(session, org)
    out = cash_svc.buffer_dict(result, cash, encs)
    audit(session, org.id, member.user_id, "calc.buffer_days", "org", org.id,
          f"Buffer days {out['buffer_days']}", {"inputs": out["inputs"], "output": {
              "buffer_days": out["buffer_days"], "unencumbered": out["unencumbered"], "floor": out["floor"]}})
    return out
