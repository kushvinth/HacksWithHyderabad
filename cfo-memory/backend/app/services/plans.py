"""CA monthly plan (§13.2): not_sent -> waiting_review -> changes_requested / signed_off.

Sending notifies every active CA member in-app; nothing leaves the system.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    Action, CashEvent, Counterparty, Decision, Invoice, Member, Org, PaymentProfile, Plan, User, utcnow,
)
from app.engine import money_str
from app.services.common import add_feed, audit, jsonable, notify
from app.services.team_snapshot import statutory_upcoming, try_snapshot

SENDABLE = ("not_sent", "changes_requested")
REVIEW_VERDICTS = {"sign_off": "signed_off", "signed_off": "signed_off",
                   "request_changes": "changes_requested", "changes_requested": "changes_requested"}


def plan_dict(plan: Plan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "month": plan.month,
        "title": plan.title,
        "status": plan.status,
        "items": plan.items or [],
        "summary": plan.summary or {},
        "created_by": plan.created_by,
        "sent_at": plan.sent_at.isoformat() if plan.sent_at else None,
        "reviewed_by": plan.reviewed_by,
        "review_notes": plan.review_notes,
        "created_at": plan.created_at.isoformat() if plan.created_at else None,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
    }


def build_items(session: Session, org: Org, month: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Decisions, pending actions, holds, statutory alerts, profile changes + projection summary."""
    items: list[dict[str, Any]] = []
    decisions = session.scalars(
        select(Decision).where(
            Decision.org_id == org.id,
            or_(Decision.id.like(f"decision-{month}-%"),
                Decision.status.in_(("draft", "evaluating", "awaiting_approval", "committed", "review_due"))),
        ).order_by(Decision.id)
    )
    for d in decisions:
        items.append({"type": "decision", "id": d.id, "title": d.title, "status": d.status,
                      "chosen_option_id": d.chosen_option_id})
    for a in session.scalars(
        select(Action).where(Action.org_id == org.id, Action.status == "pending").order_by(Action.created_at)
    ):
        items.append({"type": "action", "id": a.id, "title": a.title or a.kind, "kind": a.kind, "status": a.status})
    for e in session.scalars(
        select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.status == "on_hold").order_by(CashEvent.id)
    ):
        items.append({"type": "hold", "id": e.id, "title": e.label, "amount": money_str(e.amount),
                      "date": e.nominal_date.isoformat()})
    for inv in session.scalars(
        select(Invoice).where(Invoice.org_id == org.id, Invoice.dispute_status == "on_hold").order_by(Invoice.id)
    ):
        items.append({"type": "hold", "id": inv.id, "title": f"Invoice {inv.number}",
                      "amount": money_str(inv.total), "reason": inv.hold_reason})
    for s in statutory_upcoming(session, org, days=30):
        items.append({"type": "statutory_alert", "id": s["event_id"], "title": s["supplier"] or s["label"],
                      "kind": s["kind"], "amount": money_str(s["amount"]), "due_date": s["due_date"].isoformat(),
                      "due_day": s["due_day"]})
    for p in session.scalars(
        select(PaymentProfile).where(PaymentProfile.org_id == org.id, PaymentProfile.status == "active")
    ):
        drift = p.drift or {}
        if p.version > 1 or p.source != "observed" or drift.get("kind"):
            cp = session.get(Counterparty, p.counterparty_id)
            items.append({"type": "profile_change", "id": p.id, "title": cp.name if cp else p.counterparty_id,
                          "version": p.version, "source": p.source, "statement": p.statement,
                          "drift": jsonable(drift) if drift else None})
    counts = {t: sum(1 for i in items if i["type"] == t)
              for t in ("decision", "action", "hold", "statutory_alert", "profile_change")}
    summary: dict[str, Any] = {"as_of": org.business_date.isoformat(), "item_counts": counts}
    snap, err = try_snapshot(session, org)
    if snap is None:
        summary["projection_error"] = err.code if err is not None else "unavailable"
    else:
        proj = snap.memory
        summary.update({
            "cash_today": money_str(snap.cash_today),
            "floor": money_str(snap.floor),
            "lowest": money_str(proj.lowest),
            "lowest_day": proj.lowest_day,
            "first_breach_day": proj.first_breach_day,
            "days_under_floor": proj.days_under_floor,
            "books_lowest": money_str(snap.books.lowest),
        })
    return items, summary


def list_plans(session: Session, org: Org) -> list[Plan]:
    return list(session.scalars(
        select(Plan).where(Plan.org_id == org.id).order_by(Plan.created_at.desc(), Plan.id.desc())
    ))


def get_plan(session: Session, org: Org, plan_id: str) -> Plan:
    plan = session.get(Plan, plan_id)
    if plan is None or plan.org_id != org.id:
        raise AppError("not_found", "Plan not found", status=404)
    return plan


def create_plan(session: Session, org: Org, user: User, month: Optional[str] = None,
                title: Optional[str] = None) -> tuple[Plan, bool]:
    """Create (or refresh an unsent) plan for `month` (YYYY-MM, default business month). Returns (plan, created)."""
    month = month or org.business_date.strftime("%Y-%m")
    if len(month) != 7 or month[4] != "-" or not (month[:4] + month[5:]).isdigit():
        raise AppError("validation_error", "month must be YYYY-MM", status=422, details={"month": month})
    existing = session.scalar(
        select(Plan).where(Plan.org_id == org.id, Plan.month == month).order_by(Plan.created_at.desc()).limit(1)
    )
    items, summary = build_items(session, org, month)
    if existing is not None:
        if existing.status not in SENDABLE:
            raise AppError("conflict", f"Plan for {month} is already {existing.status}", status=409,
                           details={"plan_id": existing.id, "status": existing.status})
        existing.items, existing.summary = items, summary
        if title:
            existing.title = title
        session.flush()
        audit(session, org.id, user.id, "plan.refreshed", "plan", existing.id, f"Plan {month} refreshed",
              {"items": len(items), "summary": summary})
        return existing, False
    plan = Plan(org_id=org.id, month=month, title=title or f"Monthly plan {month}", status="not_sent",
                items=items, summary=summary, created_by=user.id)
    session.add(plan)
    session.flush()
    audit(session, org.id, user.id, "plan.created", "plan", plan.id, f"Plan {month} created",
          {"items": len(items), "summary": summary})
    return plan, True


def send_plan(session: Session, org: Org, plan_id: str, user: User) -> tuple[Plan, list[str]]:
    """not_sent/changes_requested -> waiting_review; notify CA members. Returns (plan, notified user ids)."""
    plan = get_plan(session, org, plan_id)
    if plan.status not in SENDABLE:
        raise AppError("invalid_state", f"Cannot send a plan that is {plan.status}", status=409,
                       details={"status": plan.status})
    cas = list(session.scalars(
        select(Member).where(Member.org_id == org.id, Member.role == "ca", Member.status == "active")
    ))
    if not cas:
        raise AppError("no_ca", "Invite a CA before sending the plan", status=409)
    plan.status = "waiting_review"
    plan.sent_at = utcnow()
    session.flush()
    notified = sorted({m.user_id for m in cas})
    for uid in notified:
        notify(session, org.id, uid, f"{plan.title or 'Monthly plan'} is ready for your review",
               f"{len(plan.items or [])} item(s) for {plan.month}.", ref_type="plan", ref_id=plan.id)
    add_feed(session, org.id, "ca_review", f"Plan {plan.month} sent to CA",
             f"Sent to {len(notified)} CA member(s).", ref_type="plan", ref_id=plan.id)
    audit(session, org.id, user.id, "plan.sent", "plan", plan.id, f"Plan {plan.month} sent for review",
          {"notified": notified})
    return plan, notified


def review_plan(session: Session, org: Org, plan_id: str, user: User, verdict: str,
                notes: Optional[str] = None) -> Plan:
    """CA review: waiting_review -> signed_off / changes_requested; notifies the sender and founders."""
    target = REVIEW_VERDICTS.get(verdict)
    if target is None:
        raise AppError("validation_error", "decision must be sign_off or request_changes", status=422,
                       details={"decision": verdict})
    if target == "changes_requested" and not (notes or "").strip():
        raise AppError("validation_error", "notes are required when requesting changes", status=422)
    plan = get_plan(session, org, plan_id)
    if plan.status != "waiting_review":
        raise AppError("invalid_state", f"Plan is {plan.status}, not waiting_review", status=409,
                       details={"status": plan.status})
    plan.status = target
    plan.reviewed_by = user.id
    plan.review_notes = notes
    session.flush()
    title = (f"CA signed off {plan.month} plan" if target == "signed_off"
             else f"CA requested changes to {plan.month} plan")
    recipients = {m.user_id for m in session.scalars(
        select(Member).where(Member.org_id == org.id, Member.status == "active",
                             Member.role.in_(("founder", "admin")))
    )}
    if plan.created_by:
        recipients.add(plan.created_by)
    for uid in sorted(recipients):
        notify(session, org.id, uid, title, notes, ref_type="plan", ref_id=plan.id)
    add_feed(session, org.id, "ca_review", title, notes, ref_type="plan", ref_id=plan.id)
    audit(session, org.id, user.id, f"plan.{target}", "plan", plan.id, title, {"notes": notes})
    return plan
