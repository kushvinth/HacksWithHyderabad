"""Legacy demo endpoints (/api/v1/tenants/...) moved verbatim from the old main.py.

Served by app.api.service.CFOService; deleted together with the legacy modules (spec §5).
"""

from __future__ import annotations

import threading
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.api.deps import get_auth
from app.api.errors import AppError


def _require_demo(request: Request) -> None:
    """The legacy playground serves only the synthetic demo tenant and exists only in demo mode."""
    settings = getattr(request.app.state, "settings", None)
    if settings is None or not getattr(settings, "demo_mode", False):
        raise AppError("not_found", "Legacy demo endpoints are disabled", status=404)


router = APIRouter(tags=["legacy"], dependencies=[Depends(_require_demo)])

_service: Optional[Any] = None
_service_lock = threading.Lock()


def get_service() -> Any:
    """Build CFOService on first use, never at import.

    The legacy playground always runs on the in-process Hindsight stand-in, whatever
    HINDSIGHT_API_ENABLED says: its seed does synchronous retains and its forecast calls reflect,
    and no request may block on either (or fail because Hindsight is still starting). The real
    memory path is the /api/v1/orgs API with its outbox and workers.
    """
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                from app.api.service import CFOService
                from app.memory.hindsight_client import InMemoryHindsightClient

                _service = CFOService(hindsight=InMemoryHindsightClient())
    return _service


class _LazyService:
    def __getattr__(self, name: str) -> Any:
        return getattr(get_service(), name)


service = _LazyService()


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    rationale: str = ""


class VoipSimulateP2PRequest(BaseModel):
    invoice_id: str
    promised_date: str
    payment_rule: str
    approved_by_human: bool = False


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, (ValueError, TypeError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


@router.get("/api/v1/tenants/{tenant_id}/forecast")
def get_forecast(tenant_id: str, use_memory: bool = True) -> dict[str, object]:
    try:
        return service.get_forecast(tenant_id, use_memory=use_memory)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/v1/tenants/{tenant_id}/compare")
def get_compare(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_compare(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/v1/tenants/{tenant_id}/playbooks")
def get_playbooks(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_playbooks(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/api/v1/tenants/{tenant_id}/approvals/{action_id}/decide", dependencies=[Depends(get_auth)])
def decide_approval(
    tenant_id: str,
    action_id: str,
    body: ApprovalDecisionRequest,
) -> dict[str, object]:
    try:
        return service.decide_approval(
            tenant_id=tenant_id,
            action_id=action_id,
            decision=body.decision,
            rationale=body.rationale,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/api/v1/tenants/{tenant_id}/voip/simulate-p2p", dependencies=[Depends(get_auth)])
def simulate_voip_p2p(
    tenant_id: str,
    body: VoipSimulateP2PRequest,
) -> dict[str, object]:
    try:
        return service.simulate_voip_p2p(
            tenant_id=tenant_id,
            invoice_id=body.invoice_id,
            promised_date=body.promised_date,
            payment_rule=body.payment_rule,
            approved_by_human=body.approved_by_human,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/v1/tenants/{tenant_id}/eval/replay")
def get_eval_replay(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_eval_replay(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/v1/tenants/{tenant_id}/memory")
def get_memory_evidence(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_memory_evidence(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/v1/tenants/{tenant_id}/mcp/servers")
def list_mcp_servers(tenant_id: str) -> list[dict[str, object]]:
    try:
        return service.list_mcp_servers(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc
