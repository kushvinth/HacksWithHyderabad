"""Demo seed/login/reset (§15, §18.1). Only active when settings.demo_mode is on."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_role
from app.api.errors import AppError
from app.db.models import AuthSession, Member, Org
from app.memory.port import MemoryPort
from app.seed import reset_apex, seed_apex
from app.services.common import audit, memory_status

router = APIRouter(tags=["demo"])


def _require_demo(request: Request) -> None:
    settings = getattr(request.app.state, "settings", None)
    if settings is None or not getattr(settings, "demo_mode", False):
        raise AppError("not_found", "Demo endpoints are disabled", status=404)


def is_demo_org(org: Optional[Org]) -> bool:
    """Only orgs built by seed_apex carry profile.demo == 'apex' (not settable through PATCH /profile)."""
    return org is not None and (org.profile or {}).get("demo") == "apex"


class SeedRequest(BaseModel):
    sync_memory: bool = True


class LoginRequest(BaseModel):
    member: Literal["founder", "ca"]
    org_id: Optional[str] = None


@router.post("/demo/seed", dependencies=[Depends(_require_demo)])
def demo_seed(
    body: Optional[SeedRequest] = None,
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    existing = _existing_demo_org(session)
    if existing is not None:
        # Seeding is idempotent: the seeded decision ids are global, so a second seed would collide.
        tokens, members = {}, {}
        for role in ("founder", "ca"):
            member = session.scalar(
                select(Member).where(Member.org_id == existing.id, Member.role == role, Member.status == "active")
            )
            if member is not None:
                auth = AuthSession(user_id=member.user_id, org_id=existing.id, member_id=member.id)
                session.add(auth)
                session.flush()
                tokens[role], members[role] = auth.token, member.id
        return {
            "org_id": existing.id,
            "tokens": tokens,
            "members": members,
            "business_date": existing.business_date.isoformat(),
            "outbox_rows": 0,
            "memory_synced": 0,
            "memory_status": memory_status(session, existing, memory),
            "reused": True,
        }
    result = seed_apex(session, memory, sync_memory=(body.sync_memory if body else True))
    org = session.get(Org, result.org_id)
    return {
        "org_id": result.org_id,
        "tokens": {"founder": result.founder_token, "ca": result.ca_token},
        "members": {"founder": result.founder_member_id, "ca": result.ca_member_id},
        "business_date": org.business_date.isoformat() if org else None,
        "outbox_rows": result.outbox_rows,
        "memory_synced": result.memory_synced,
        "memory_status": memory_status(session, org, memory) if org else "degraded",
    }


def _existing_demo_org(session: Session) -> Optional[Org]:
    candidates = session.scalars(
        select(Org).where(Org.slug == "apex-precision", Org.status == "active").order_by(Org.created_at.desc())
    )
    return next((o for o in candidates if is_demo_org(o)), None)


@router.post("/demo/login", dependencies=[Depends(_require_demo)])
def demo_login(body: LoginRequest, session: Session = Depends(get_session)) -> dict[str, Any]:
    if body.org_id:
        org = session.get(Org, body.org_id)
        if not is_demo_org(org) or org.status != "active":
            org = None
    else:
        candidates = session.scalars(
            select(Org).where(Org.slug == "apex-precision", Org.status == "active").order_by(Org.created_at.desc())
        )
        org = next((o for o in candidates if is_demo_org(o)), None)
    if org is None:
        raise AppError("not_found", "No demo org; call POST /demo/seed first", status=404)
    member = session.scalar(
        select(Member).where(Member.org_id == org.id, Member.role == body.member, Member.status == "active")
    )
    if member is None:
        raise AppError("not_found", f"No {body.member} member in this org", status=404)
    auth = AuthSession(user_id=member.user_id, org_id=org.id, member_id=member.id)
    session.add(auth)
    session.flush()
    audit(session, org.id, member.user_id, "demo.login", "member", member.id, f"Demo login as {body.member}")
    return {"org_id": org.id, "token": auth.token, "member_id": member.id, "role": member.role}


@router.post("/orgs/{org_id}/demo/reset", dependencies=[Depends(_require_demo)])
def demo_reset(
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    if not is_demo_org(org):
        raise AppError("not_found", "Not a demo organisation", status=404)
    org_id = org.id
    result = reset_apex(session, memory, org_id)
    audit(session, org_id, member.user_id, "demo.reset", "org", org_id, "Demo org reset to the Apex seed")
    org = session.get(Org, org_id)
    return {
        "org_id": org_id,
        "business_date": org.business_date.isoformat() if org else None,
        "outbox_rows": result.outbox_rows,
        "memory_synced": result.memory_synced,
        "memory_status": memory_status(session, org, memory) if org else "degraded",
    }
