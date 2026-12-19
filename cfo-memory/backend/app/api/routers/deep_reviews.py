"""Deep reviews for a decision (§10.6, §11.7)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.api.errors import AppError
from app.db.models import Decision, Member, Org
from app.memory.port import MemoryPort
from app.services.common import memory_status
from app.services.deep_review import enqueue_deep_review, list_reviews, review_to_dict, run_review_by_id

router = APIRouter(tags=["deep-reviews"])


class DeepReviewRequest(BaseModel):
    level: int = 2
    question: Optional[str] = None


@router.get("/orgs/{org_id}/decisions/{decision_id}/deep-reviews")
def get_deep_reviews(
    decision_id: str,
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    dec = session.get(Decision, decision_id)
    if dec is None or dec.org_id != org.id:
        raise AppError("not_found", "Decision not found", status=404)
    items = [review_to_dict(r) for r in list_reviews(session, org, decision_id)]
    if member.role == "ca":
        # Reflect has no tag scope yet: its founder-lens text never reaches a CA (§13.1).
        items = [{**i, "result": None, "lens_note": "Deep reviews read founder-lens memory and are hidden in the CA lens"}
                 for i in items]
    return {"items": items, "memory_status": memory_status(session, org, memory)}


@router.post("/orgs/{org_id}/decisions/{decision_id}/deep-reviews", status_code=202)
def post_deep_review(
    decision_id: str,
    request: Request,
    background: BackgroundTasks,
    body: Optional[DeepReviewRequest] = None,
    ctx: tuple[Org, Member] = Depends(require_tag("Decisions")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> JSONResponse:
    org, member = ctx
    if member.role == "ca":
        raise AppError("forbidden", "Deep reviews read founder-lens memory and are not available in the CA lens",
                       status=403, details={"lens": "ca"})
    body = body or DeepReviewRequest()
    row = enqueue_deep_review(session, org, member.user_id, decision_id=decision_id,
                              question=body.question, level=body.level)
    session.commit()
    settings = request.app.state.settings
    if not getattr(settings, "workers_enabled", False):
        background.add_task(run_review_by_id, request.app.state.session_factory, memory, row.id,
                            float(getattr(settings, "hindsight_reflect_timeout_s", 600)))
    return JSONResponse(status_code=202, content={"deep_review_id": row.id, "status": row.status,
                                                  "memory_status": memory_status(session, org, memory)},
                        background=background)
