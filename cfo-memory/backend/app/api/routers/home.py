"""GET /orgs/{org_id}/home (§19)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.db.models import Member, Org
from app.services.home import home_payload

router = APIRouter(tags=["home"])


@router.get("/orgs/{org_id}/home")
def get_home(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: Any = Depends(get_memory),
) -> dict[str, Any]:
    org, _member = ctx
    return home_payload(session, org, memory)
