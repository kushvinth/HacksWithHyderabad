"""FastAPI dependencies: session, memory, auth, org membership, access tags and roles (§18)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, Header, Path, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import AuthSession, Member, Org, User
from app.db.session import get_session
from app.memory.port import MemoryPort

ALL_TAGS: tuple[str, ...] = ("Cash", "Bank", "Invoices", "Payroll", "Investors", "Decisions")
ROLE_TAGS: dict[str, tuple[str, ...]] = {
    "founder": ALL_TAGS,
    "admin": ALL_TAGS,
    "ca": ("Cash", "Bank", "Invoices", "Decisions"),
    "viewer": ("Cash",),
    "custom": (),
}

__all__ = [
    "ALL_TAGS", "ROLE_TAGS", "get_session", "get_memory", "get_auth", "get_auth_session",
    "get_org_member", "require_tag", "require_role", "effective_tags",
]


def get_memory(request: Request) -> MemoryPort:
    """The app's MemoryPort (FakeMemory or the Hindsight adapter)."""
    return request.app.state.memory


def effective_tags(member: Member) -> set[str]:
    """Explicit member.access_tags win; otherwise the role's default tags."""
    explicit = [t for t in (member.access_tags or []) if t in ALL_TAGS]
    if explicit:
        return set(explicit)
    return set(ROLE_TAGS.get(member.role, ()))


def _bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError("unauthorized", "Missing bearer token", status=401)
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise AppError("unauthorized", "Missing bearer token", status=401)
    return token


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def session_expiry(auth: AuthSession, ttl_hours: float) -> Optional[datetime]:
    """Explicit expires_at wins; else created_at + SESSION_TTL_HOURS (ttl <= 0 means no expiry)."""
    if auth.expires_at is not None:
        return _aware(auth.expires_at)
    if ttl_hours and ttl_hours > 0 and auth.created_at is not None:
        return _aware(auth.created_at) + timedelta(hours=ttl_hours)
    return None


def get_auth_session(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    session: Session = Depends(get_session),
) -> AuthSession:
    """Resolve the bearer token to a live (unrevoked, unexpired) AuthSession or raise 401."""
    token = _bearer(authorization)
    auth = session.scalar(select(AuthSession).where(AuthSession.token == token))
    if auth is None or auth.revoked_at is not None:
        raise AppError("unauthorized", "Invalid or expired token", status=401)
    cfg = getattr(request.app.state, "settings", None)
    exp = session_expiry(auth, float(getattr(cfg, "session_ttl_hours", 0) or 0))
    if exp is not None and exp < datetime.now(timezone.utc):
        raise AppError("unauthorized", "Invalid or expired token", status=401)
    if auth.org_id:
        request.scope.setdefault("state", {})["org_id"] = auth.org_id
    return auth


def get_auth(
    auth: AuthSession = Depends(get_auth_session),
    session: Session = Depends(get_session),
) -> User:
    """Bearer token -> AuthSession -> User (401 otherwise)."""
    user = session.get(User, auth.user_id)
    if user is None:
        raise AppError("unauthorized", "Invalid or expired token", status=401)
    return user


def get_org_member(
    org_id: str = Path(...),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> tuple[Org, Member]:
    """(Org, Member) for the caller; a non-member (or missing org) gets 404 (§18.1)."""
    member = session.scalar(
        select(Member).where(
            Member.org_id == org_id, Member.user_id == user.id, Member.status == "active"
        )
    )
    org = session.get(Org, org_id) if member is not None else None
    if member is None or org is None or org.status == "erased":
        raise AppError("not_found", "Organisation not found", status=404)
    return org, member


def require_tag(tag: str) -> Callable[..., tuple[Org, Member]]:
    """Dependency factory: caller must hold the access tag (Cash, Bank, Invoices, Payroll, Investors, Decisions)."""
    if tag not in ALL_TAGS:
        raise ValueError(f"unknown access tag {tag!r}")

    def _dep(ctx: tuple[Org, Member] = Depends(get_org_member)) -> tuple[Org, Member]:
        if tag not in effective_tags(ctx[1]):
            raise AppError("forbidden", f"Requires access tag {tag}", status=403, details={"tag": tag})
        return ctx

    _dep.__name__ = f"require_tag_{tag.lower()}"
    return _dep


def require_role(*roles: str) -> Callable[..., tuple[Org, Member]]:
    """Dependency factory: caller's member.role must be one of roles."""
    allowed = set(roles)

    def _dep(ctx: tuple[Org, Member] = Depends(get_org_member)) -> tuple[Org, Member]:
        if ctx[1].role not in allowed:
            raise AppError(
                "forbidden", "Role not permitted", status=403, details={"allowed_roles": sorted(allowed)}
            )
        return ctx

    _dep.__name__ = "require_role_" + "_".join(sorted(allowed))
    return _dep
