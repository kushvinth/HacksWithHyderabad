"""Fixture connectors (§16.3): catalogue and per-org connections. Founder or admin connects."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_org_member, get_session, require_role
from app.db.models import Member, Org
from app.services import connectors as svc

router = APIRouter(tags=["connectors"])


@router.get("/connectors")
def list_connectors(category: Optional[str] = None) -> dict[str, Any]:
    return svc.list_catalogue(category)


@router.get("/orgs/{org_id}/connections")
def list_connections(ctx: tuple[Org, Member] = Depends(get_org_member)) -> dict[str, Any]:
    return {"items": svc.list_connections(ctx[0]), "next_cursor": None}


@router.get("/orgs/{org_id}/connections/{provider}")
def get_connection(provider: str, ctx: tuple[Org, Member] = Depends(get_org_member)) -> dict[str, Any]:
    return svc.get_connection(ctx[0], provider)


@router.post("/orgs/{org_id}/connections/{provider}")
def connect(
    provider: str,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    return svc.connect(session, org, member.user_id, provider)


@router.delete("/orgs/{org_id}/connections/{provider}")
def disconnect(
    provider: str,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    return svc.disconnect(session, org, member.user_id, provider)
