from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.service import CFOService
from app.config import settings

app = FastAPI(title="CFO-Memory API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

service = CFOService()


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


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "cfo-memory-backend",
        "demo_mock_connectors": settings.demo_mock_connectors,
        "default_currency": settings.default_currency,
    }


@app.get("/api/v1/tenants/{tenant_id}/forecast")
def get_forecast(tenant_id: str, use_memory: bool = True) -> dict[str, object]:
    try:
        return service.get_forecast(tenant_id, use_memory=use_memory)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/v1/tenants/{tenant_id}/compare")
def get_compare(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_compare(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/v1/tenants/{tenant_id}/playbooks")
def get_playbooks(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_playbooks(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@app.post("/api/v1/tenants/{tenant_id}/approvals/{action_id}/decide")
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


@app.post("/api/v1/tenants/{tenant_id}/voip/simulate-p2p")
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


@app.get("/api/v1/tenants/{tenant_id}/eval/replay")
def get_eval_replay(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_eval_replay(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/v1/tenants/{tenant_id}/memory")
def get_memory_evidence(tenant_id: str) -> dict[str, object]:
    try:
        return service.get_memory_evidence(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/v1/tenants/{tenant_id}/mcp/servers")
def list_mcp_servers(tenant_id: str) -> list[dict[str, object]]:
    try:
        return service.list_mcp_servers(tenant_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc
