"""Statutory routes (spec §8.2-§8.5, §19): alerts and stand-alone calculators."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.db.models import Member, Org
from app.engine import EngineError
from app.memory.port import MemoryPort
from app.services import statutory as stat_svc
from app.services.common import audit, memory_status

router = APIRouter(tags=["statutory"])


@router.get("/orgs/{org_id}/statutory/alerts")
def statutory_alerts(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    out = stat_svc.statutory_alerts(session, org)
    out["memory_status"] = memory_status(session, org, memory)
    return out


def _run(
    name: str,
    fn: Callable[[Session, Org, dict[str, Any]], dict[str, Any]],
    session: Session,
    ctx: tuple[Org, Member],
    body: dict[str, Any],
) -> dict[str, Any]:
    org, member = ctx
    try:
        out = fn(session, org, body)
    except EngineError as exc:
        raise stat_svc.engine_error_to_app(exc) from exc
    audit(session, org.id, member.user_id, f"calc.{name}", "org", org.id, f"{name} calculator",
          {"inputs": body, "output": out})
    return out


@router.post("/orgs/{org_id}/calculators/arbitrage")
def calc_arbitrage(
    body: dict[str, Any] = Body(...),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return _run("arbitrage", stat_svc.calc_arbitrage, session, ctx, body)


@router.post("/orgs/{org_id}/calculators/hire")
def calc_hire(
    body: dict[str, Any] = Body(...),
    ctx: tuple[Org, Member] = Depends(require_tag("Payroll")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return _run("hire", stat_svc.calc_hire, session, ctx, body)


@router.post("/orgs/{org_id}/calculators/msme-exposure")
def calc_msme_exposure(
    body: dict[str, Any] = Body(...),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return _run("msme_exposure", stat_svc.calc_msme_exposure, session, ctx, body)
