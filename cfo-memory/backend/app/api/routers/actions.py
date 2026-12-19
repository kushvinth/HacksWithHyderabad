"""Approvals: list actions and decide approve / reject / edit (§12.3)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_org_member, get_session, require_role
from app.api.errors import AppError
from app.api.routers._collections_common import actor_id
from app.db.models import Member, Org, User
from app.services import actions as actions_service

router = APIRouter(tags=["actions"])

# Outbound kinds a client may create directly; others are created by their own services.
CLIENT_KINDS = ("reminder", "gst_holdback_notice", "counter_offer")


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject|edit)$")
    reason: Optional[str] = None
    edits: Optional[dict[str, Any]] = None


class ActionIn(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=300)
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = None


@router.get("/orgs/{org_id}/actions")
def list_actions(
    status: Optional[str] = Query(default=None),
    kind: Optional[str] = Query(default=None),
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    if status is not None and status not in actions_service.ACTION_STATUSES:
        raise AppError("invalid_status", f"status must be one of {list(actions_service.ACTION_STATUSES)}",
                       status=422)
    rows = [a for a in actions_service.list_actions(session, org, status=status, kind=kind)
            if actions_service.can_see(member, a)]
    return {"items": [actions_service.serialize_action(a, org) for a in rows], "next_cursor": None}


@router.post("/orgs/{org_id}/actions")
def create_action(
    body: ActionIn,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    if body.kind not in CLIENT_KINDS:
        raise AppError("invalid_kind", f"kind must be one of {list(CLIENT_KINDS)}", status=422)
    payload = dict(body.payload)
    if payload.get("invoice_id"):
        from app.services import collections as coll

        coll.assert_chaseable(session, coll.get_receivable_invoice(session, org, str(payload["invoice_id"])))
    action, created = actions_service.create_action(
        session, org, body.kind, body.title, payload, actor=actor_id(user),
        idempotency_key=body.idempotency_key or idempotency_key,
    )
    return {"action": actions_service.serialize_action(action, org), "created": created}


@router.get("/orgs/{org_id}/actions/{action_id}")
def get_action(
    action_id: str,
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    action = actions_service.get_action(session, org, action_id)
    if not actions_service.can_see(member, action):
        raise AppError("not_found", "Action not found", status=404)
    actions_service.expire_if_due(session, org, action)
    return actions_service.serialize_action(action, org)


@router.post("/orgs/{org_id}/actions/{action_id}/decide")
def decide_action(
    action_id: str,
    body: DecideIn,
    request: Request,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    action = actions_service.get_action(session, org, action_id)
    action = actions_service.decide(
        session, org, action, body.decision, actor=actor_id(user), reason=body.reason,
        edits=body.edits, member=member, memory=getattr(request.app.state, "memory", None),
    )
    return actions_service.serialize_action(action, org)
