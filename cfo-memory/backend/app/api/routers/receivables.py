"""Collections: receivables list, holds, call and message drafts (§12.1, §12.2)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_session, require_tag
from app.api.errors import AppError
from app.api.routers._collections_common import actor_id, speaker
from app.db.models import Member, Org, User
from app.services import calls as calls_service
from app.services import collections as coll
from app.services.actions import serialize_action
from app.services.common import memory_status

router = APIRouter(tags=["collections"])

RISKS = ("on_hold", "late_risk", "overdue", "on_time")


class HoldIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    status: str = "on_hold"


class ReleaseIn(BaseModel):
    reason: Optional[str] = None


class DraftIn(BaseModel):
    lang: str = "en"
    contact_name: Optional[str] = None
    idempotency_key: Optional[str] = None


def _mem(request: Request) -> Any:
    return getattr(request.app.state, "memory", None)


@router.get("/orgs/{org_id}/receivables")
def list_receivables(
    request: Request,
    risk: Optional[str] = Query(default=None),
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    if risk is not None and risk not in RISKS:
        raise AppError("invalid_risk", f"risk must be one of {list(RISKS)}", status=422)
    items = coll.list_receivables(session, org, risk=risk)
    return {
        "as_of": org.business_date.isoformat(),
        "items": items,
        "next_cursor": None,
        "memory_status": memory_status(session, org, _mem(request)),
    }


@router.post("/orgs/{org_id}/receivables/{invoice_id}/hold")
def hold_invoice(
    invoice_id: str,
    body: HoldIn,
    request: Request,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    invoice = coll.get_receivable_invoice(session, org, invoice_id)
    if coll.is_held(invoice):
        raise AppError("invoice_on_hold", "Invoice is already on hold", status=409,
                       details={"invoice_id": invoice.id, "hold_reason": invoice.hold_reason})
    result = coll.place_hold(session, org, invoice, actor=actor_id(user), speaker=speaker(user, member),
                             reason=body.reason, status=body.status)
    return {**result, "memory_status": memory_status(session, org, _mem(request))}


@router.post("/orgs/{org_id}/receivables/{invoice_id}/release")
def release_invoice(
    invoice_id: str,
    request: Request,
    body: Optional[ReleaseIn] = None,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, member = ctx
    invoice = coll.get_receivable_invoice(session, org, invoice_id)
    result = coll.release_hold(session, org, invoice, actor=actor_id(user), speaker=speaker(user, member),
                               reason=body.reason if body else None)
    return {**result, "memory_status": memory_status(session, org, _mem(request))}


@router.post("/orgs/{org_id}/receivables/{invoice_id}/call-drafts")
def call_draft(
    invoice_id: str,
    body: Optional[DraftIn] = None,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    body = body or DraftIn()
    invoice = coll.get_receivable_invoice(session, org, invoice_id)
    action, created = calls_service.create_call_draft(
        session, org, invoice, actor=actor_id(user), lang=body.lang,
        contact_name=body.contact_name, idempotency_key=body.idempotency_key,
    )
    return {"action": serialize_action(action, org), "created": created}


@router.post("/orgs/{org_id}/receivables/{invoice_id}/message-drafts")
def message_draft(
    invoice_id: str,
    body: Optional[DraftIn] = None,
    ctx: tuple[Org, Member] = Depends(require_tag("Invoices")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    body = body or DraftIn()
    invoice = coll.get_receivable_invoice(session, org, invoice_id)
    action, created = calls_service.create_message_draft(
        session, org, invoice, actor=actor_id(user), lang=body.lang,
        contact_name=body.contact_name, idempotency_key=body.idempotency_key,
    )
    return {"action": serialize_action(action, org), "created": created}
