"""Chat (§17.4): POST returns 202 with a chat_id, GET returns the answer when ready."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_org_member, get_session
from app.api.errors import AppError
from app.db.models import ChatMessage, Member, Org
from app.memory.port import MemoryPort
from app.services.chat import chat_to_dict, classify, create_chat, process_chat

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@router.post("/orgs/{org_id}/chat", status_code=202)
def post_chat(
    body: ChatRequest,
    request: Request,
    background: BackgroundTasks,
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> JSONResponse:
    org, member = ctx
    row = create_chat(session, org, member, body.question)
    session.commit()
    background.add_task(process_chat, request.app.state.session_factory, memory, row.id)
    return JSONResponse(status_code=202, content={"chat_id": row.id, "status": row.status,
                                                  "intent": classify(body.question)}, background=background)


@router.get("/orgs/{org_id}/chat/{chat_id}")
def get_chat(
    chat_id: str,
    ctx: tuple[Org, Member] = Depends(get_org_member),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    row = session.get(ChatMessage, chat_id)
    if row is None or row.org_id != org.id or (row.user_id != member.user_id and member.role not in ("founder", "admin")):
        raise AppError("not_found", "Chat not found", status=404)
    return chat_to_dict(row)
