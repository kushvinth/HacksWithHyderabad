"""Onboarding and organisation profile (§16.1): POST /orgs, GET/PATCH /orgs/{id}/profile, GET /orgs/{id}/runway."""

from __future__ import annotations

from typing import Any, Optional, Union

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_org_member, get_session, require_role
from app.db.models import AuthSession, Member, Org, User
from app.memory.port import MemoryPort
from app.services import onboarding
from app.services.common import memory_status

router = APIRouter(tags=["onboarding"])

MoneyIn = Optional[Union[int, str]]


class OnboardingAnswers(BaseModel):
    """The 11 onboarding answers. Money fields are strings or integers (never floats)."""

    model_config = ConfigDict(extra="ignore", strict=False)

    name: str
    company: str
    sells: Optional[str] = None
    stage: Optional[str] = None
    team_size: Optional[Union[int, str]] = None
    cash: MoneyIn = None
    monthly_spend: MoneyIn = None
    monthly_revenue: MoneyIn = None
    customer_terms: Optional[str] = None
    floor: Optional[Union[int, str, dict[str, Any]]] = None
    worries: Optional[Union[str, list[str]]] = None
    email: Optional[str] = None
    consent: bool = True


class ProfilePatch(BaseModel):
    answers: Optional[dict[str, Any]] = None
    org: Optional[dict[str, Any]] = None


@router.post("/orgs", status_code=201)
def create_org(
    body: OnboardingAnswers,
    authorization: Optional[str] = Header(default=None),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    """Create an org from onboarding answers (no auth needed: this is how a founder signs up).

    A signed-in caller may create another org for their own account; an unauthenticated call naming an
    email that is already registered gets 409 (never a session for that user).
    """
    caller = _optional_user(session, authorization)
    answers = body.model_dump(exclude={"email", "consent"})
    for key in ("cash", "monthly_spend", "monthly_revenue"):
        if isinstance(answers.get(key), float):  # pragma: no cover - pydantic keeps ints as ints
            answers[key] = None
    return onboarding.create_org(session, memory, answers, email=body.email, consent=body.consent, caller=caller)


def _optional_user(session: Session, authorization: Optional[str]) -> Optional[User]:
    """The signed-in user for an optional bearer token (None when absent, revoked or expired)."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    auth = session.scalar(select(AuthSession).where(AuthSession.token == token))
    if auth is None or auth.revoked_at is not None:
        return None
    if auth.expires_at is not None:
        exp = auth.expires_at if auth.expires_at.tzinfo else auth.expires_at.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            return None
    return session.get(User, auth.user_id)


@router.get("/orgs/{org_id}/profile")
def get_profile(
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _ = ctx
    return {**onboarding.org_summary(org), "memory_status": memory_status(session, org, memory)}


@router.patch("/orgs/{org_id}/profile")
def patch_profile(
    body: ProfilePatch,
    ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    return onboarding.update_profile(session, org, member.user_id, body.model_dump(exclude_none=True))


@router.get("/orgs/{org_id}/runway")
def get_runway(
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    return onboarding.org_runway(session, org).to_dict()
