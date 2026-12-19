"""Messaging fixture channel (§12.5, P2): text or voice note in, deterministic reply out.

Every message is channel_mode 'fixture' in the response and the audit log. Nothing is delivered.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_session, require_tag
from app.api.errors import AppError
from app.api.routers._collections_common import actor_id
from app.channels.fixtures import FixtureMessagingAdapter
from app.channels.messaging import InboundMessage
from app.db.models import Member, Org, SourceArtifact, User
from app.engine.money import ZERO, q2
from app.narrator.templates import format_inr
from app.services import collections as coll
from app.services.common import audit, memory_status

router = APIRouter(tags=["messages"])

MAX_AUDIO_BYTES = 5 * 1024 * 1024


class MessageIn(BaseModel):
    text: Optional[str] = Field(default=None, max_length=4000)
    audio_base64: Optional[str] = None
    transcript: Optional[str] = Field(default=None, max_length=4000)
    filename: Optional[str] = None


def _reply(session: Session, org: Org, inbound: InboundMessage, member: Optional[Member] = None) -> tuple[str, str]:
    """Deterministic pipeline: (intent, reply). Figures come from services, never an LLM."""
    text = inbound.text.lower()
    if any(w in text for w in ("receivable", "collect", "overdue", "who owes", "payment", "paisa", "udhaar")):
        from app.api.deps import effective_tags

        if member is None or "Invoices" not in effective_tags(member):
            return "receivables", "You don't have access to receivables. Ask a founder or admin for the Invoices tag."
        rows = coll.list_receivables(session, org)
        overdue = [r for r in rows if r["risk"] == "overdue"]
        total = q2(sum((Decimal(r["outstanding"]) for r in rows), ZERO))
        overdue_total = q2(sum((Decimal(r["outstanding"]) for r in overdue), ZERO))
        held = sum(1 for r in rows if r["on_hold"])
        return "receivables", (
            f"{len(rows)} open receivables worth {format_inr(total)}; {len(overdue)} overdue "
            f"({format_inr(overdue_total)}), {held} on hold. Open the Collections screen to approve calls."
        )
    if any(w in text for w in ("cash", "balance", "bank")):
        try:
            from app.services import cash as cash_service

            opening = cash_service.opening_cash(session, org, required=False)
        except Exception:
            opening = None
        if opening is not None and getattr(opening, "amount", None) is not None:
            return "cash", f"Cash today is {format_inr(opening.amount)}. Open the Cash screen for the 91-day view."
        return "cash", "Cash today is not available yet; import a bank statement first."
    return "help", "I can tell you about receivables or cash. Try 'who owes us money?' or 'cash today'."


@router.post("/orgs/{org_id}/messages")
def post_message(
    body: MessageIn,
    request: Request,
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    adapter = FixtureMessagingAdapter()
    audio: Optional[bytes] = None
    if body.audio_base64:
        try:
            audio = base64.b64decode(body.audio_base64, validate=True)
        except (binascii.Error, ValueError):
            raise AppError("invalid_audio", "audio_base64 is not valid base64", status=422) from None
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise AppError("invalid_audio", "audio must be 1 byte to 5 MB", status=422)
    try:
        inbound = adapter.receive(text=body.text, audio=audio, transcript=body.transcript)
    except LookupError as exc:
        raise AppError("transcript_unavailable", str(exc), status=422) from None
    except ValueError as exc:
        raise AppError("invalid_message", str(exc), status=422) from None

    artifact_id = None
    if audio is not None:
        art = SourceArtifact(
            org_id=org.id, sha256=inbound.audio_sha256 or "", kind="audio_opus",
            filename=body.filename or "voice-note.ogg", size_bytes=len(audio),
            channel_mode="fixture", status="validated", uploaded_by=user.id,
        )
        session.add(art)
        session.flush()
        artifact_id = art.id

    intent, reply_text = _reply(session, org, inbound, member)
    outbound = adapter.send(reply_text)
    audit(session, org.id, actor_id(user), "message.received", "message", artifact_id,
          f"Fixture {inbound.kind} message ({intent})",
          {"channel_mode": "fixture", "kind": inbound.kind,
           # §18.4: logs never hold raw message text (it may carry PAN or personal data).
           "text_sha256": hashlib.sha256(inbound.text.encode("utf-8")).hexdigest(), "text_len": len(inbound.text),
           "transcript_source": inbound.transcript_source, "audio_sha256": inbound.audio_sha256,
           "intent": intent, "reply": outbound.text, "delivered": False})
    return {
        "channel_mode": "fixture",
        "kind": inbound.kind,
        "transcript": inbound.text,
        "transcript_source": inbound.transcript_source,
        "artifact_id": artifact_id,
        "intent": intent,
        "reply": outbound.text,
        "delivered": False,
        "memory_status": memory_status(session, org, getattr(request.app.state, "memory", None)),
    }
