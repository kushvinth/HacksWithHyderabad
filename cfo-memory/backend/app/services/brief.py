"""Weekly brief (§14.3): eight deterministic numbers + one anomaly with a recall citation.

Stored as a FeedItem (agent 'brief', ref_type 'weekly_brief') whose numbers live in the matching
audit_log row's data. Briefs are never retained to memory (§11.4).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Counterparty, DecisionOutcome, FeedItem, Org, PaymentProfile, new_id
from app.engine import ZERO, money_str, q2, to_decimal
from app.memory.port import MemoryUnavailable
from app.narrator.templates import WeeklyBriefNumbers, brief_numbers_to_dict, weekly_brief_text
from app.services.common import add_feed, audit, jsonable
from app.services.team_snapshot import CashSnapshot, snapshot, statutory_upcoming

BRIEF_AGENT = "brief"
BRIEF_REF = "weekly_brief"
RECEIVABLE_CATEGORIES = ("receivable",)
PAYABLE_CATEGORIES = ("payable", "purchase")


def _within(snap: CashSnapshot, days: int, sign: int, categories: tuple[str, ...]) -> Decimal:
    end = snap.as_of + timedelta(days=days)
    total = ZERO
    for e in snap.inp.events:
        if e.on_hold or e.category not in categories or not (snap.as_of <= e.nominal_date <= end):
            continue
        if (sign > 0 and e.amount > 0) or (sign < 0 and e.amount < 0):
            total += abs(e.amount)
    return q2(total)


def compute_numbers(session: Session, org: Org, snap: Optional[CashSnapshot] = None) -> WeeklyBriefNumbers:
    """The eight numbers (§14.3); every value comes from the engine or a DB sum."""
    snap = snap or snapshot(session, org)
    overdue = q2(sum((e.amount for e in snap.books.overdue_unscheduled if e.amount > 0), ZERO))
    statutory = q2(sum((i["amount"] for i in statutory_upcoming(session, org, days=30)), ZERO))
    limit = to_decimal(str(org.credit_line_limit)) if org.credit_line_limit is not None else ZERO
    drawn_raw = (org.profile or {}).get("credit_line_drawn", 0)
    drawn = to_decimal(drawn_raw if isinstance(drawn_raw, (int, Decimal)) else str(drawn_raw))
    return WeeklyBriefNumbers(
        cash_today=snap.cash_today,
        buffer_days=snap.buffer.buffer_days if snap.buffer is not None else Decimal("0.0"),
        lowest_91=snap.memory.lowest,
        lowest_day=snap.memory.lowest_day,
        receivables_14d=_within(snap, 14, +1, RECEIVABLE_CATEGORIES),
        payables_14d=_within(snap, 14, -1, PAYABLE_CATEGORIES),
        statutory_30d=statutory,
        overdue_receivables=overdue,
        credit_headroom=q2(max(ZERO, limit - drawn)),
    )


def _last_brief(session: Session, org: Org) -> Optional[FeedItem]:
    return session.scalar(
        select(FeedItem)
        .where(FeedItem.org_id == org.id, FeedItem.ref_type == BRIEF_REF)
        .order_by(FeedItem.occurred_at.desc(), FeedItem.created_at.desc())
        .limit(1)
    )


def find_anomaly(session: Session, org: Org, since: Any = None) -> Optional[dict[str, Any]]:
    """Largest new broken assumption, statutory alert or drift since `since` (a datetime) or ever.

    Priority: broken assumption > statutory alert (largest amount) > drift (largest jump in days).
    """
    outcomes = select(DecisionOutcome).where(DecisionOutcome.org_id == org.id)
    if since is not None:
        outcomes = outcomes.where(DecisionOutcome.created_at > since)
    for o in session.scalars(outcomes.order_by(DecisionOutcome.created_at.desc())):
        broken = [k for k, v in (o.verdict or {}).items() if str(v).startswith("broken")]
        if broken:
            return {"kind": "broken_assumption", "ref_type": "decision", "ref_id": o.decision_id,
                    "text": f"Decision {o.decision_id}: assumption {', '.join(sorted(broken))} broke. "
                            + (o.summary or ""), "query": f"{o.decision_id} {' '.join(broken)}"}
    best_stat: Optional[tuple[Decimal, dict[str, Any]]] = None
    for item in statutory_upcoming(session, org, days=30):
        if best_stat is None or item["amount"] > best_stat[0]:
            best_stat = (item["amount"], item)
    if best_stat is not None:
        item = best_stat[1]
        who = item["supplier"] or item["label"]
        return {"kind": "statutory_alert", "ref_type": "cash_event", "ref_id": item["event_id"],
                "text": f"{who} must be paid {money_str(item['amount'])} by Day {item['due_day']} "
                        f"({item['due_date'].isoformat()}).", "query": f"{who} statutory due"}
    best_drift: Optional[tuple[Decimal, PaymentProfile]] = None
    profiles = select(PaymentProfile).where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
    if since is not None:
        profiles = profiles.where(PaymentProfile.updated_at > since)
    for p in session.scalars(profiles):
        drift = p.drift or {}
        if drift.get("kind") != "drift":
            continue
        try:
            jump = to_decimal(str(drift.get("new_median", 0))) - to_decimal(str(drift.get("old_median", 0)))
        except (TypeError, ValueError, ArithmeticError):
            jump = ZERO
        if best_drift is None or jump > best_drift[0]:
            best_drift = (jump, p)
    if best_drift is not None:
        p = best_drift[1]
        cp = session.get(Counterparty, p.counterparty_id)
        name = cp.name if cp is not None else p.counterparty_id
        d = p.drift or {}
        return {"kind": "drift", "ref_type": "payment_profile", "ref_id": p.id,
                "text": f"{name} moved from {d.get('old_median')} to {d.get('new_median')} days late.",
                "query": f"{name} payment delay"}
    return None


def _citation(org: Org, memory: Any, query: str, lens: str = "founder") -> tuple[Optional[dict[str, Any]], str]:
    """Top recall hit through the caller's lens as the anomaly's citation. Returns (citation, memory_status).

    Founder: role:founder (any). CA: role:ca all_strict, so founder-only memories never reach a CA (§13.1)."""
    if memory is None or not org.memory_bank_id:
        return None, "degraded"
    tags, match = (["role:ca"], "all_strict") if lens == "ca" else (["role:founder"], "any")
    try:
        hits = memory.recall(org.memory_bank_id, query, tags=tags, tags_match=match,
                             max_tokens=1024, timeout=2.0)
    except MemoryUnavailable:
        return None, "degraded"
    except Exception:
        return None, "degraded"
    if not hits:
        return None, "ok"
    h = hits[0]
    return {"source": "hindsight", "memory_id": h.id, "text": h.text, "occurred": h.occurred_start,
            "document_id": h.document_id}, "ok"


def _brief_dict(feed: FeedItem, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": feed.ref_id,
        "feed_id": feed.id,
        "generated_at": feed.occurred_at.isoformat() if feed.occurred_at else None,
        "as_of": data.get("as_of"),
        "numbers": data.get("numbers", {}),
        "anomaly": data.get("anomaly"),
        "text": feed.body,
    }


def generate_brief(session: Session, org: Org, memory: Any, actor: str, lens: str = "founder") -> dict[str, Any]:
    """Compute, store (feed + audit) and return the brief. Never enqueues memory."""
    last = _last_brief(session, org)
    numbers = compute_numbers(session, org)
    anomaly = find_anomaly(session, org, since=last.occurred_at if last is not None else None)
    status = "ok"
    if anomaly is not None:
        citation, status = _citation(org, memory, anomaly.pop("query"), lens)
        anomaly["citation"] = citation
        anomaly["lens"] = lens
    text = weekly_brief_text(numbers, anomaly["text"] if anomaly else None, org_name=org.name)
    brief_id = new_id("brf")
    feed = add_feed(session, org.id, BRIEF_AGENT, f"Weekly brief: {org.business_date.isoformat()}", text,
                    ref_type=BRIEF_REF, ref_id=brief_id)
    data = {
        "as_of": org.business_date.isoformat(),
        "numbers": dict(brief_numbers_to_dict(numbers)),
        "anomaly": anomaly,
    }
    audit(session, org.id, actor, "brief.generated", BRIEF_REF, feed.id, "Weekly brief generated", data)
    out = _brief_dict(feed, jsonable(data))
    out["memory_status"] = status
    return out


def latest_brief(session: Session, org: Org, lens: str = "founder") -> Optional[dict[str, Any]]:
    feed = _last_brief(session, org)
    if feed is None:
        return None
    row = session.scalar(
        select(AuditLog)
        .where(AuditLog.org_id == org.id, AuditLog.action == "brief.generated", AuditLog.target_id == feed.id)
        .limit(1)
    )
    data = dict((row.data if row is not None else None) or {})
    anomaly = data.get("anomaly")
    if lens == "ca" and isinstance(anomaly, dict) and anomaly.get("lens") != "ca" and anomaly.get("citation"):
        data["anomaly"] = {**anomaly, "citation": None}  # founder-lens citation hidden from the CA
    return _brief_dict(feed, data)
