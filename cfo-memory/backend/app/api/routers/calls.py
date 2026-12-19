"""Call results (§12.4): promise, stated rule, dispute. 409 unless the call was approved."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_session, require_tag
from app.api.routers._collections_common import actor_id, speaker
from app.db.models import Member, Org, User
from app.services import calls as calls_service
from app.services.actions import get_action, serialize_action
from app.services.common import memory_status

router = APIRouter(tags=["calls"])


class StatedRuleIn(BaseModel):
    statement: Optional[str] = None
    median_delay_days: Optional[int] = Field(default=None, ge=0)
    condition_document: Optional[str] = None
    delay_with_document: Optional[int] = Field(default=None, ge=0)
    delay_without_document: Optional[int] = Field(default=None, ge=0)


class CallResultIn(BaseModel):
    outcome: str = Field(pattern="^(promise|stated_rule|dispute|no_answer)$")
    promised_date: Optional[str] = None
    amount: Optional[str] = None
    rule: Optional[StatedRuleIn] = None
    dispute_reason: Optional[str] = None
    note: Optional[str] = None


@router.post("/orgs/{org_id}/calls/{action_id}/result")
def call_result(
    action_id: str,
    body: CallResultIn,
    request: Request,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    action = get_action(session, org, action_id)
    result = calls_service.record_call_result(
        session, org, action, actor=actor_id(user), speaker=speaker(user, member),
        outcome=body.outcome, promised_date=body.promised_date, amount=body.amount,
        rule=body.rule.model_dump() if body.rule else None,
        dispute_reason=body.dispute_reason, note=body.note, user_id=user.id,
    )
    return {
        "result": result,
        "action": serialize_action(action, org),
        "memory_status": memory_status(session, org, getattr(request.app.state, "memory", None)),
    }
