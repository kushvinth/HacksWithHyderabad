"""Proactive alert sweeps (§14.2): breach forecast, drift, 14-day statutory dues.

Each sweep is idempotent per (org, ref_type, ref_id): an alert already in the feed is not repeated.
Alerts become feed items plus in-app notifications for founders/admins (and CAs for statutory).
Callable from a scheduler: ``run_sweeps(session, org)``.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Counterparty, FeedItem, Member, Org, PaymentProfile
from app.engine import money_str
from app.narrator.templates import reason_breach
from app.services import statutory as stat_svc
from app.services.common import add_feed, audit, notify
from app.services.team_snapshot import CashSnapshot, snapshot, try_snapshot

SYSTEM_ACTOR = "system:alerts"


def _already(session: Session, org: Org, ref_type: str, ref_id: str) -> bool:
    return session.scalar(
        select(FeedItem.id).where(
            FeedItem.org_id == org.id, FeedItem.ref_type == ref_type, FeedItem.ref_id == ref_id
        ).limit(1)
    ) is not None


def _recipients(session: Session, org: Org, roles: tuple[str, ...]) -> list[str]:
    rows = session.scalars(
        select(Member).where(Member.org_id == org.id, Member.status == "active", Member.role.in_(roles))
    )
    return sorted({m.user_id for m in rows})


def _raise(session: Session, org: Org, agent: str, kind: str, ref_id: str, title: str, body: str,
           roles: tuple[str, ...], data: dict[str, Any]) -> Optional[dict[str, Any]]:
    if _already(session, org, kind, ref_id):
        return None
    feed = add_feed(session, org.id, agent, title, body, ref_type=kind, ref_id=ref_id)
    for user_id in _recipients(session, org, roles):
        notify(session, org.id, user_id, title, body, ref_type=kind, ref_id=ref_id)
    audit(session, org.id, SYSTEM_ACTOR, f"alert.{kind}", kind, ref_id, title, data)
    return {"kind": kind, "ref_id": ref_id, "title": title, "body": body, "feed_id": feed.id}


def sweep_breach(session: Session, org: Org, snap: Optional[CashSnapshot] = None) -> list[dict[str, Any]]:
    """Memory-mode forecast breaches the floor within 91 days -> one alert per breach date."""
    snap = snap or snapshot(session, org)
    proj = snap.memory
    if proj.first_breach_day is None:
        return []
    breach_date = proj.series[proj.first_breach_day].date
    title = f"Cash forecast breaches the floor on Day {proj.first_breach_day}"
    body = reason_breach(proj.floor, proj.days_under_floor, proj.first_breach_day)
    if proj.first_negative_day is not None:
        body += f" Cash goes negative on Day {proj.first_negative_day}."
    alert = _raise(
        session, org, "cash_watch", "breach_forecast", f"breach:{breach_date.isoformat()}", title, body,
        ("founder", "admin"),
        {"first_breach_day": proj.first_breach_day, "lowest": money_str(proj.lowest),
         "lowest_day": proj.lowest_day, "floor": money_str(proj.floor), "days_under_floor": proj.days_under_floor},
    )
    return [alert] if alert else []


def sweep_drift(session: Session, org: Org) -> list[dict[str, Any]]:
    """Active payment profiles whose drift JSON is flagged (§9.3)."""
    out: list[dict[str, Any]] = []
    rows = session.scalars(
        select(PaymentProfile).where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
    )
    for p in rows:
        drift = p.drift or {}
        kind = drift.get("kind")
        if kind not in ("drift", "improved"):
            continue
        cp = session.get(Counterparty, p.counterparty_id)
        name = cp.name if cp is not None else p.counterparty_id
        old, new = drift.get("old_median"), drift.get("new_median")
        verb = "slowed" if kind == "drift" else "sped up"
        title = f"{name} has {verb}: paying {new} days late instead of {old}"
        body = f"{name} moved from about {old} to {new} days late on recent payments."
        alert = _raise(session, org, "collections", "drift", p.id, title, body, ("founder", "admin"),
                       {"counterparty_id": p.counterparty_id, "drift": drift})
        if alert:
            out.append(alert)
    return out


def sweep_statutory(session: Session, org: Org, actor: str = SYSTEM_ACTOR) -> list[dict[str, Any]]:
    """14-day MSE cliffs, Rule 37, GST blocks: delegated to the statutory service (idempotent)."""
    return stat_svc.sweep_statutory(session, org, actor=actor)


def run_sweeps(session: Session, org: Org) -> list[dict[str, Any]]:
    """All sweeps for one org, in the caller's transaction. Returns newly raised alerts.

    Without reconciled opening cash the breach sweep is skipped (fail closed, §8.6).
    """
    snap, _err = try_snapshot(session, org)
    breach = sweep_breach(session, org, snap) if snap is not None else []
    return [*breach, *sweep_drift(session, org), *sweep_statutory(session, org)]
