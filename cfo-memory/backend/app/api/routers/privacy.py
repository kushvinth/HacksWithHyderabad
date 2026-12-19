"""Privacy (§18.4): consents and two-step DPDP erasure. Erasure is founder-only."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_org_member, get_session, require_role
from app.db.models import Member, Org
from app.memory.port import MemoryPort
from app.services import privacy as svc

router = APIRouter(tags=["privacy"])


class ConsentRequest(BaseModel):
    purpose: str
    action: str = "grant"  # grant | withdraw
    text_version: str = "v1"


class ErasureRequest(BaseModel):
    action_id: Optional[str] = None
    confirm: bool = False


@router.get("/orgs/{org_id}/consents")
def list_consents(
    ctx: tuple[Org, Member] = Depends(get_org_member), session: Session = Depends(get_session),
) -> dict[str, Any]:
    return {"items": svc.list_consents(session, ctx[0]), "next_cursor": None}


@router.post("/orgs/{org_id}/consents")
def record_consent(
    body: ConsentRequest,
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    from app.api.errors import AppError

    if body.action not in ("grant", "withdraw"):
        raise AppError("validation_error", "action must be grant or withdraw", status=422)
    org, member = ctx
    return svc.record_consent(session, org, member.user_id, body.purpose, body.action == "grant", body.text_version)


@router.post("/orgs/{org_id}/erasure", status_code=202)
def erasure(
    request: Request,
    body: Optional[ErasureRequest] = None,
    ctx: tuple[Org, Member] = Depends(require_role("founder")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    """Step 1 (no action_id): create the pending dpdp_erasure approval. Step 2: {action_id, confirm: true}."""
    org, member = ctx
    if body is not None and body.action_id and body.confirm:
        return svc.confirm_erasure(session, org, member, memory, body.action_id)
    return svc.request_erasure(session, org, member, request.app.state.settings.blob_dir)
