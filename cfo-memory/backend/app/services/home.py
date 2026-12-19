"""GET /home payload (§19): cash today, buffer, floor, 91-day lowest, needs-you, agent cards, feed."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Action, Decision, FeedItem, Org, ReviewJob
from app.engine import money_str
from app.services.agents import agent_cards, feed_item_dict, latest_plan
from app.services.common import memory_status
from app.services.team_snapshot import try_snapshot

DRAFT_DECISION_STATUSES = ("draft", "evaluating")
OPEN_REVIEW_JOB_STATUSES = ("queued", "retry_wait", "leased")


def _decision_amount(d: Decision) -> str | None:
    """Order value / amount from the decision inputs as a 2-dp string, or None."""
    inputs = d.inputs or {}
    for key in ("order_value", "amount", "order_amount", "value"):
        raw = inputs.get(key)
        if raw in (None, ""):
            continue
        try:
            return money_str(abs(Decimal(str(raw))))
        except (InvalidOperation, ValueError, TypeError):
            continue
    return None


def _recommended_lowest(d: Decision) -> str | None:
    """Memory-view lowest cash of the recommended option, if the decision was evaluated."""
    ev = d.evaluation or {}
    rec = ev.get("recommended_option_id")
    for opt in ev.get("options") or []:
        if isinstance(opt, dict) and rec is not None and opt.get("option_id") == rec:
            memory = opt.get("memory") or {}
            return memory.get("lowest") if isinstance(memory, dict) else None
    return None


def needs_you(session: Session, org: Org) -> list[dict[str, Any]]:
    """Pending actions, draft decisions, an unsent plan and overdue reviews, most urgent first."""
    out: list[dict[str, Any]] = []
    for a in session.scalars(
        select(Action).where(Action.org_id == org.id, Action.status == "pending").order_by(Action.created_at)
    ):
        out.append({"type": "action", "id": a.id, "kind": a.kind, "title": a.title or a.kind.replace("_", " "),
                    "ref_type": a.ref_type, "ref_id": a.ref_id})
    for d in session.scalars(
        select(Decision).where(Decision.org_id == org.id, Decision.status.in_(DRAFT_DECISION_STATUSES))
        .order_by(Decision.created_at)
    ):
        out.append({"type": "decision", "id": d.id, "kind": d.status, "title": d.title,
                    "ref_type": "decision", "ref_id": d.id, "status": d.status,
                    "amount": _decision_amount(d), "recommended_lowest": _recommended_lowest(d)})
    plan = latest_plan(session, org)
    if plan is not None and plan.status in ("not_sent", "changes_requested"):
        label = "Send" if plan.status == "not_sent" else "Revise and resend"
        out.append({"type": "plan", "id": plan.id, "kind": plan.status,
                    "title": f"{label} the {plan.month} plan to your CA", "ref_type": "plan", "ref_id": plan.id})
    seen: set[str] = set()
    for job in session.scalars(
        select(ReviewJob).where(ReviewJob.org_id == org.id, ReviewJob.status.in_(OPEN_REVIEW_JOB_STATUSES),
                                ReviewJob.run_on < org.business_date).order_by(ReviewJob.run_on)
    ):
        seen.add(job.decision_id)
        out.append({"type": "review", "id": job.id, "kind": job.kind,
                    "title": f"{job.kind} review overdue for {job.decision_id}",
                    "ref_type": "decision", "ref_id": job.decision_id, "run_on": job.run_on.isoformat()})
    for d in session.scalars(
        select(Decision).where(Decision.org_id == org.id, Decision.status == "review_due")
    ):
        if d.id not in seen:
            out.append({"type": "review", "id": d.id, "kind": "review_due", "title": f"Review due: {d.title}",
                        "ref_type": "decision", "ref_id": d.id})
    return out


def latest_feed(session: Session, org: Org, limit: int = 5) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(FeedItem).where(FeedItem.org_id == org.id)
        .order_by(FeedItem.occurred_at.desc(), FeedItem.created_at.desc()).limit(limit)
    )
    return [feed_item_dict(r) for r in rows]


def home_payload(session: Session, org: Org, memory: Any = None) -> dict[str, Any]:
    """Home screen. Without reconciled cash the money fields are null and `missing` says what to add."""
    snap, err = try_snapshot(session, org)
    out: dict[str, Any] = {
        "org": {"id": org.id, "name": org.name, "business_date": org.business_date.isoformat()},
        "as_of": org.business_date.isoformat(),
        "cash_today": None, "cash_source": None, "buffer_days": None, "buffer": None,
        "floor": None, "floor_days": org.floor_days, "lowest": None, "books_lowest": None,
        "missing": [],
    }
    if snap is None:
        assert err is not None
        out["missing"].append({"code": err.code, "message": err.message, "details": err.details})
    else:
        proj = snap.memory
        lowest_date = proj.series[proj.lowest_day].date if proj.series else None
        buf = snap.buffer
        out.update({
            "cash_today": money_str(snap.cash_today),
            "cash_source": snap.cash_source,
            "buffer_days": format(buf.buffer_days, "f") if buf is not None else None,
            "buffer": None if buf is None else {
                "buffer_days": format(buf.buffer_days, "f"),
                "encumbered": money_str(buf.encumbered),
                "unencumbered": money_str(buf.unencumbered),
                "deficit": money_str(buf.deficit),
                "daily_fixed": money_str(buf.daily_fixed),
                "sector_median_days": buf.sector_median_days,
            },
            "floor": money_str(snap.floor),
            "lowest": {
                "mode": "memory",
                "amount": money_str(proj.lowest),
                "day": proj.lowest_day,
                "date": lowest_date.isoformat() if lowest_date else None,
                "first_breach_day": proj.first_breach_day,
                "first_negative_day": proj.first_negative_day,
                "days_under_floor": proj.days_under_floor,
            },
            "books_lowest": {"amount": money_str(snap.books.lowest), "day": snap.books.lowest_day},
        })
    out["needs_you"] = needs_you(session, org)
    out["agents"] = agent_cards(session, org, memory=memory, snap=snap)
    out["feed"] = latest_feed(session, org, 5)
    out["memory_status"] = memory_status(session, org, memory)
    return out
