"""GET /orgs/{org_id}/eval/report (§22): measured tables only, nothing claimed beyond them."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_org_member, get_session, require_role
from app.db.models import Action, Member, Org
from app.eval.replay import DEFAULT_SEED, run_replay
from app.eval.security import leakage_check, redaction_check, sebi_check
from app.memory.port import MemoryPort
from app.services.common import memory_status

router = APIRouter(tags=["eval"])


def _store_leakage(request: Request, memory: MemoryPort) -> None:
    """Background job: the cross-tenant leakage probe (bank creates, a sync retain and a reflect)."""
    result = leakage_check(memory)
    result["ran_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    request.app.state.eval_leakage = result


def _security(request: Request) -> dict[str, Any]:
    """Cheap local checks now; the leakage probe's last stored result (never run inside a GET)."""
    leak = getattr(request.app.state, "eval_leakage", None) or {
        "status": "not_run", "passed": None,
        "note": "POST /orgs/{org_id}/eval/security-probe runs the cross-tenant probe in the background",
    }
    red = redaction_check()
    sebi = sebi_check()
    return {"cross_tenant_leakage": leak, "redaction": red, "sebi_refusal": sebi,
            "passed": bool(leak.get("passed") and red["passed"] and sebi["passed"])}


@router.get("/orgs/{org_id}/eval/report")
def eval_report(
    request: Request,
    seed: int = Query(DEFAULT_SEED),
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _ = ctx
    unapproved = int(session.scalar(
        select(func.count()).select_from(Action).where(
            Action.org_id == org.id, Action.status == "executed", Action.decided_by.is_(None))
    ) or 0)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tier1": {
            "replay": run_replay(seed),
            "security": _security(request),
            "unapproved_actions": unapproved,
        },
        "tier2": {"status": "not_run", "note": "LLM ablation (P2) is not part of the default report"},
        "memory_status": memory_status(session, org, memory),
    }


@router.post("/orgs/{org_id}/eval/security-probe", status_code=202)
def run_security_probe(
    request: Request,
    background: BackgroundTasks,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    memory: MemoryPort = Depends(get_memory),
) -> JSONResponse:
    """Queue the leakage probe (reflect + retains) off the request path; GET /eval/report shows the result."""
    background.add_task(_store_leakage, request, memory)
    return JSONResponse(status_code=202, content={"status": "queued"}, background=background)
