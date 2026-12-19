"""Agent cards, derived on read from current state (§14.1). Nothing here writes."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Action, Decision, DeepReview, FeedItem, Org, Plan
from app.services.common import outbox_pending
from app.services.team_snapshot import CashSnapshot, open_statutory_alerts, try_snapshot

AGENTS: tuple[tuple[str, str], ...] = (
    ("cash_watch", "Cash Watch"),
    ("decision_lab", "Decision Lab"),
    ("collections", "Collections"),
    ("memory", "Memory"),
    ("ca_review", "CA Review"),
)
AGENT_NAMES = dict(AGENTS)
COLLECTION_ACTION_KINDS = ("call", "reminder", "counter_offer")
PLAN_STATE_TO_CARD = {
    None: "done",
    "not_sent": "needs_you",
    "changes_requested": "needs_you",
    "waiting_review": "working",
    "signed_off": "done",
}


# Feed writers that are not one of the five cards, folded into the closest card so its
# "recent" list fills (e.g. the weekly brief and bank/books connectors are Cash Watch work).
EXTRA_FEED_AGENTS: dict[str, tuple[str, ...]] = {
    "cash_watch": ("brief", "weekly_brief", "connectors", "connector", "imports", "statutory", "gst", "msme",
                   "cash", "system"),
    "decision_lab": ("decision", "decisions", "deep_review"),
    "collections": ("collection", "receivables"),
    "memory": ("outbox", "memory_sync"),
    "ca_review": ("plan", "plans", "ca"),
}


def agent_aliases(agent_id: str) -> tuple[str, ...]:
    """Feed rows may name the agent by id ('cash_watch'), display name ('Cash Watch') or a
    non-card writer ('brief', 'connectors') mapped onto the closest card."""
    name = AGENT_NAMES.get(agent_id, agent_id)
    return tuple(sorted({agent_id, name, name.lower(), agent_id.replace("_", "-"),
                         *EXTRA_FEED_AGENTS.get(agent_id, ())}))


def feed_item_dict(item: FeedItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "agent": item.agent,
        "title": item.title,
        "body": item.body,
        "ref_type": item.ref_type,
        "ref_id": item.ref_id,
        "occurred_at": item.occurred_at.isoformat() if item.occurred_at else None,
    }


def recent_feed(session: Session, org: Org, agent_id: str, limit: int = 3) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(FeedItem)
        .where(FeedItem.org_id == org.id, FeedItem.agent.in_(agent_aliases(agent_id)))
        .order_by(FeedItem.occurred_at.desc(), FeedItem.created_at.desc())
        .limit(limit)
    )
    return [feed_item_dict(r) for r in rows]


def _count(session: Session, stmt: Any) -> int:
    return int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)


def _card(session: Session, org: Org, agent_id: str, state: str, summary: str, count: int = 0,
          detail: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    return {
        "agent": agent_id,
        "name": AGENT_NAMES[agent_id],
        "state": state,
        "summary": summary,
        "count": count,
        "detail": detail or {},
        "recent": recent_feed(session, org, agent_id),
    }


def cash_watch_card(session: Session, org: Org, snap: Optional[CashSnapshot],
                    missing: Optional[str] = None) -> dict[str, Any]:
    alerts = open_statutory_alerts(session, org)
    if snap is None:
        return _card(session, org, "cash_watch", "needs_you",
                     "Add a reconciled bank balance so Cash Watch can forecast.", 1 + len(alerts),
                     {"missing": missing, "statutory_alerts": len(alerts)})
    breach = snap.memory.first_breach_day
    breach_soon = breach is not None and breach <= 30
    if breach_soon or alerts:
        parts = []
        if breach_soon:
            parts.append(f"Cash falls below the floor on Day {breach}")
        if alerts:
            parts.append(f"{len(alerts)} statutory alert(s) open")
        return _card(session, org, "cash_watch", "needs_you", "; ".join(parts) + ".",
                     count=len(alerts) + (1 if breach_soon else 0),
                     detail={"first_breach_day": breach, "statutory_alerts": len(alerts)})
    summary = (
        f"No floor breach within 30 days (first breach Day {breach})." if breach is not None
        else "No floor breach in the next 91 days."
    )
    return _card(session, org, "cash_watch", "done", summary,
                 detail={"first_breach_day": breach, "statutory_alerts": 0})


def decision_lab_card(session: Session, org: Org) -> dict[str, Any]:
    evaluated = _count(session, select(Decision.id).where(
        Decision.org_id == org.id, Decision.status == "evaluating", Decision.evaluation.is_not(None)))
    pending_commits = _count(session, select(Action.id).where(
        Action.org_id == org.id, Action.status == "pending", Action.kind == "commit_decision"))
    drafts = _count(session, select(Decision.id).where(Decision.org_id == org.id, Decision.status == "draft"))
    reviews = _count(session, select(DeepReview.id).where(
        DeepReview.org_id == org.id, DeepReview.status.in_(("queued", "running"))))
    detail = {"evaluated_uncommitted": evaluated, "pending_commits": pending_commits,
              "drafts": drafts, "deep_reviews_running": reviews}
    if evaluated or pending_commits:
        n = evaluated + pending_commits
        return _card(session, org, "decision_lab", "needs_you",
                     f"{n} evaluated decision(s) waiting for your call.", n, detail)
    if drafts or reviews:
        return _card(session, org, "decision_lab", "working",
                     f"{drafts} draft decision(s), {reviews} deep review(s) running.", drafts + reviews, detail)
    return _card(session, org, "decision_lab", "done", "No open decisions.", 0, detail)


def collections_card(session: Session, org: Org, snap: Optional[CashSnapshot]) -> dict[str, Any]:
    pending = _count(session, select(Action.id).where(
        Action.org_id == org.id, Action.status == "pending", Action.kind.in_(COLLECTION_ACTION_KINDS)))
    late = [s for s in snap.memory.shifted if (s.delay_days or 0) > 0 and s.amount > 0] if snap else []
    overdue = [e for e in snap.books.overdue_unscheduled if e.amount > 0] if snap else []
    detail = {"pending_actions": pending, "late_risk_invoices": len(late), "overdue": len(overdue)}
    if pending:
        return _card(session, org, "collections", "needs_you",
                     f"{pending} call(s) or message(s) waiting for approval.", pending, detail)
    if late or overdue:
        n = len(late) + len(overdue)
        return _card(session, org, "collections", "working",
                     f"Watching {n} late-risk or overdue receivable(s).", n, detail)
    return _card(session, org, "collections", "done", "No late-risk receivables.", 0, detail)


def memory_card(session: Session, org: Org, memory: Any = None) -> dict[str, Any]:
    pending = outbox_pending(session, org.id)
    healthy = True
    if memory is not None:
        try:
            healthy = bool(memory.health())
        except Exception:
            healthy = False
    detail = {"outbox_pending": pending, "memory_healthy": healthy}
    if pending:
        msg = f"Syncing {pending} memory write(s)." + ("" if healthy else " Memory is unreachable; will retry.")
        return _card(session, org, "memory", "working", msg, pending, detail)
    return _card(session, org, "memory", "done",
                 "Memory is up to date." if healthy else "Memory is unreachable; reads are degraded.", 0, detail)


def latest_plan(session: Session, org: Org) -> Optional[Plan]:
    return session.scalar(
        select(Plan).where(Plan.org_id == org.id).order_by(Plan.created_at.desc(), Plan.id.desc()).limit(1)
    )


def ca_review_card(session: Session, org: Org) -> dict[str, Any]:
    plan = latest_plan(session, org)
    status = plan.status if plan is not None else None
    state = PLAN_STATE_TO_CARD.get(status, "working")
    summaries = {
        None: "No monthly plan yet.",
        "not_sent": "This month's plan is ready to send to your CA.",
        "waiting_review": "Waiting for your CA to review the plan.",
        "changes_requested": "Your CA asked for changes to the plan.",
        "signed_off": "Your CA signed off the plan.",
    }
    detail = {"plan_id": plan.id if plan else None, "plan_status": status, "month": plan.month if plan else None}
    return _card(session, org, "ca_review", state, summaries.get(status, f"Plan is {status}."),
                 1 if state == "needs_you" else 0, detail)


def agent_cards(session: Session, org: Org, memory: Any = None, snap: Optional[CashSnapshot] = None) -> list[dict[str, Any]]:
    """The five cards in fixed order (§14.1). Works without opening cash (Cash Watch then asks for it)."""
    missing = None
    if snap is None:
        snap, err = try_snapshot(session, org)
        missing = err.code if err is not None else None
    return [
        cash_watch_card(session, org, snap, missing),
        decision_lab_card(session, org),
        collections_card(session, org, snap),
        memory_card(session, org, memory),
        ca_review_card(session, org),
    ]
