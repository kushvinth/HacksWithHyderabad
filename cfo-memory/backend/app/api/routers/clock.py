"""Demo clock route (spec §15.3): POST /orgs/{org_id}/clock/advance."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_role
from app.db.models import Member, Org
from app.services import clock as clock_svc
from app.services.common import memory_status

router = APIRouter(tags=["clock"])


class AdvanceBody(BaseModel):
    days: Optional[int] = None
    to_day: Optional[int] = None
    to_date: Optional[date] = None


@router.post("/orgs/{org_id}/clock/advance")
def advance_clock(body: AdvanceBody, ctx: tuple[Org, Member] = Depends(require_role("founder", "admin")),
                  session: Session = Depends(get_session), memory: Any = Depends(get_memory)) -> dict[str, Any]:
    org, member = ctx
    result = clock_svc.advance(session, org, days=body.days, to_day=body.to_day, to_date=body.to_date,
                               memory=memory, actor=member.user_id)
    result["memory_status"] = memory_status(session, org, memory)
    return result
