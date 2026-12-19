"""Session endpoints: who am I, and logout (revoke the current bearer token)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import effective_tags, get_auth_session, get_session, session_expiry
from app.api.errors import AppError
from app.db.models import AuthSession, Member, Org, User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def me(
    request: Request,
    auth: AuthSession = Depends(get_auth_session),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    user = session.get(User, auth.user_id)
    if user is None:
        raise AppError("unauthorized", "Invalid or expired token", status=401)
    rows = session.execute(
        select(Member, Org).join(Org, Org.id == Member.org_id).where(
            Member.user_id == user.id, Member.status == "active", Org.status != "erased"
        )
    ).all()
    cfg = request.app.state.settings
    exp = session_expiry(auth, float(getattr(cfg, "session_ttl_hours", 0) or 0))
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email, "language": user.language},
        "memberships": [
            {
                "org_id": org.id,
                "org_name": org.name,
                "member_id": member.id,
                "role": member.role,
                "access_tags": sorted(effective_tags(member)),
                "display_name": member.display_name,
            }
            for member, org in rows
        ],
        "session": {
            "id": auth.id,
            "org_id": auth.org_id,
            "expires_at": exp.isoformat() if exp else None,
        },
    }


@router.post("/logout")
def logout(
    auth: AuthSession = Depends(get_auth_session),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    row = session.get(AuthSession, auth.id)
    if row is not None:
        row.revoked_at = datetime.now(timezone.utc)
    return {"ok": True, "revoked": True}
