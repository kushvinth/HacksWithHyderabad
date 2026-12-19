"""Team screens: agent cards, feed, notifications, weekly brief (§14)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_auth, get_memory, get_org_member, get_session, require_tag
from app.api.errors import AppError
from app.db.models import FeedItem, Member, Notification, Org, User, utcnow
from app.services.agents import agent_aliases, agent_cards, feed_item_dict
from app.services.brief import generate_brief, latest_brief
from app.services.common import audit, memory_status

router = APIRouter(tags=["team"])


def _offset(cursor: Optional[str]) -> int:
    if not cursor:
        return 0
    try:
        value = int(cursor)
    except ValueError:
        raise AppError("validation_error", "Invalid cursor", status=422, details={"cursor": cursor})
    return max(0, value)


@router.get("/orgs/{org_id}/agents")
def get_agents(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: Any = Depends(get_memory),
) -> dict[str, Any]:
    org, _ = ctx
    return {"items": agent_cards(session, org, memory=memory), "next_cursor": None,
            "memory_status": memory_status(session, org, memory)}


@router.get("/orgs/{org_id}/feed")
def get_feed(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    agent: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    org, _ = ctx
    offset = _offset(cursor)
    stmt = select(FeedItem).where(FeedItem.org_id == org.id)
    if agent:
        stmt = stmt.where(FeedItem.agent.in_(agent_aliases(agent)))
    rows = list(session.scalars(
        stmt.order_by(FeedItem.occurred_at.desc(), FeedItem.created_at.desc(), FeedItem.id.desc())
        .offset(offset).limit(limit + 1)
    ))
    more = len(rows) > limit
    return {"items": [feed_item_dict(r) for r in rows[:limit]],
            "next_cursor": str(offset + limit) if more else None}


def _notification_dict(n: Notification) -> dict[str, Any]:
    return {"id": n.id, "title": n.title, "body": n.body, "ref_type": n.ref_type, "ref_id": n.ref_id,
            "read": n.read_at is not None, "read_at": n.read_at.isoformat() if n.read_at else None,
            "created_at": n.created_at.isoformat() if n.created_at else None}


def _mine(org: Org, user: User):  # noqa: ANN202
    return (Notification.org_id == org.id,
            or_(Notification.user_id == user.id, Notification.user_id.is_(None)))


@router.get("/orgs/{org_id}/notifications")
def get_notifications(
    ctx: tuple[Org, Member] = Depends(get_org_member),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
    unread: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    org, _ = ctx
    offset = _offset(cursor)
    stmt = select(Notification).where(*_mine(org, user))
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = list(session.scalars(
        stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).offset(offset).limit(limit + 1)
    ))
    unread_count = len(list(session.scalars(
        select(Notification.id).where(*_mine(org, user), Notification.read_at.is_(None))
    )))
    more = len(rows) > limit
    return {"items": [_notification_dict(n) for n in rows[:limit]],
            "next_cursor": str(offset + limit) if more else None, "unread_count": unread_count}


@router.post("/orgs/{org_id}/notifications/{notification_id}/read")
def read_notification(
    notification_id: str,
    ctx: tuple[Org, Member] = Depends(get_org_member),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    org, _ = ctx
    n = session.get(Notification, notification_id)
    if n is None or n.org_id != org.id or (n.user_id is not None and n.user_id != user.id):
        raise AppError("not_found", "Notification not found", status=404)
    if n.read_at is None:
        n.read_at = utcnow()
        session.flush()
        audit(session, org.id, user.id, "notification.read", "notification", n.id, "Notification read")
    return _notification_dict(n)


@router.get("/orgs/{org_id}/brief/latest")
def get_latest_brief(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: Any = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    brief = latest_brief(session, org, lens="ca" if member.role == "ca" else "founder")
    if brief is None:
        raise AppError("not_found", "No weekly brief yet", status=404)
    brief["memory_status"] = memory_status(session, org, memory)
    return brief


@router.post("/orgs/{org_id}/brief/generate", status_code=201)
def post_generate_brief(
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    user: User = Depends(get_auth),
    session: Session = Depends(get_session),
    memory: Any = Depends(get_memory),
) -> dict[str, Any]:
    org, member = ctx
    brief = generate_brief(session, org, memory, actor=user.id, lens="ca" if member.role == "ca" else "founder")
    if brief.get("memory_status") == "ok":
        brief["memory_status"] = memory_status(session, org, memory)
    return brief
