"""Memory endpoints: belief card, timeline, corrections, memory status (§19, §11.6, §11.8)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_memory, get_org_member, get_session, require_tag
from app.api.errors import AppError
from app.db.models import Member, Org, User
from app.memory.port import MemoryPort
from app.services import memory_service as svc

router = APIRouter(tags=["memory"])


class CorrectionIn(BaseModel):
    target_type: Literal["payment_profile", "gst_holdback", "memory"] = "payment_profile"
    counterparty_id: Optional[str] = None
    memory_id: Optional[str] = None
    kind: Optional[Literal["wrong", "changed"]] = None
    new: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(min_length=1)


def _lens(member: Member, requested: Optional[str]) -> str:
    lens = svc.lens_for(member)
    if requested and requested != lens:
        if lens == "ca":  # a CA can never widen to the founder lens
            raise AppError("forbidden", "CA members read through the CA lens", status=403)
        if requested not in ("founder", "ca"):
            raise AppError("invalid_lens", "lens must be founder or ca", status=422)
        lens = requested
    return lens


@router.get("/orgs/{org_id}/counterparties/{cp_id}/belief")
def get_belief(
    cp_id: str,
    lens: Optional[str] = Query(default=None),
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    return svc.belief_card(session, org, memory, cp_id, _lens(member, lens))


@router.get("/orgs/{org_id}/counterparties/{cp_id}/timeline")
def get_timeline(
    cp_id: str,
    lens: Optional[str] = Query(default=None),
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    return svc.timeline(session, org, memory, cp_id, _lens(member, lens))


@router.post("/orgs/{org_id}/corrections", status_code=201)
def post_correction(
    body: CorrectionIn,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    return svc.apply_correction(session, org, member, user, body.model_dump(), memory)


@router.get("/orgs/{org_id}/memory/status")
def get_memory_status(
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    return svc.memory_status_detail(session, org, memory)
