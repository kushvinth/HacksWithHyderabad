"""People (§16.2, §18.2): members, 7-day invites, accept, role/tag edits. Founder or admin manages."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_org_member, get_session, require_role
from app.db.models import AuthSession, Member, Org, User
from app.services import members as svc

router = APIRouter(tags=["members"])


class InviteRequest(BaseModel):
    email: str
    role: str = "viewer"
    access_tags: Optional[list[str]] = None


class AcceptRequest(BaseModel):
    name: Optional[str] = None


class MemberPatch(BaseModel):
    role: Optional[str] = None
    access_tags: Optional[list[str]] = None
    status: Optional[str] = None


@router.get("/orgs/{org_id}/members")
def list_members(
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return {"items": svc.list_members(session, ctx[0]), "next_cursor": None}


@router.post("/orgs/{org_id}/invites", status_code=201)
def create_invite(
    body: InviteRequest,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    return svc.create_invite(session, org, member, body.email, body.role, body.access_tags)


@router.post("/invites/{token}/accept")
def accept_invite(
    token: str,
    body: Optional[AcceptRequest] = None,
    authorization: Optional[str] = Header(default=None),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Accept an invite. Signed-in callers join as themselves; others get a new user and token."""
    user: Optional[User] = None
    if authorization and authorization.lower().startswith("bearer "):
        from sqlalchemy import select

        auth = session.scalar(select(AuthSession).where(AuthSession.token == authorization.split(" ", 1)[1].strip()))
        if auth is not None and auth.revoked_at is None:
            user = session.get(User, auth.user_id)
    return svc.accept_invite(session, token, name=body.name if body else None, user=user)


@router.patch("/orgs/{org_id}/members/{member_id}")
def patch_member(
    member_id: str,
    body: MemberPatch,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    return svc.update_member(session, org, member, member_id, body.model_dump(exclude_unset=True))
