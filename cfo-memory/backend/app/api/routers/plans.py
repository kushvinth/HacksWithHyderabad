"""CA monthly plan (§13.2). Decisions tag to create/send; CA role to review (§18.2)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_session, require_role, require_tag
from app.db.models import Member, Org, User
from app.services.plans import create_plan, get_plan, list_plans, plan_dict, review_plan, send_plan

router = APIRouter(tags=["plans"])


class PlanCreate(BaseModel):
    month: Optional[str] = Field(default=None, description="YYYY-MM; defaults to the business month")
    title: Optional[str] = None


class PlanReview(BaseModel):
    decision: str = Field(description="sign_off | request_changes")
    notes: Optional[str] = None


@router.get("/orgs/{org_id}/plans")
def get_plans(
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    return {"items": [plan_dict(p) for p in list_plans(session, org)], "next_cursor": None}


@router.post("/orgs/{org_id}/plans")
def post_plan(
    body: Optional[PlanCreate] = None,
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> JSONResponse:
    org, _ = ctx
    body = body or PlanCreate()
    plan, created = create_plan(session, org, user, month=body.month, title=body.title)
    out = plan_dict(plan)
    return JSONResponse(out, status_code=201 if created else 200)


@router.get("/orgs/{org_id}/plans/{plan_id}")
def get_one_plan(
    plan_id: str,
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    return plan_dict(get_plan(session, org, plan_id))


@router.post("/orgs/{org_id}/plans/{plan_id}/send")
def post_send_plan(
    plan_id: str,
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    plan, notified = send_plan(session, org, plan_id, user)
    return {**plan_dict(plan), "notified_user_ids": notified}


@router.post("/orgs/{org_id}/plans/{plan_id}/review")
def post_review_plan(
    plan_id: str,
    body: PlanReview,
    ctx: tuple[Org, Member] = Depends(require_role("ca")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    return plan_dict(review_plan(session, org, plan_id, user, body.decision, body.notes))
