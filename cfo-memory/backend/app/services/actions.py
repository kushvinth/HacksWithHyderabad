"""Generic approval state machine for outbound actions (§12.3).

pending -> approved / rejected / edited(-> pending) -> executed / failed / expired.
Nothing is delivered externally: "executed" means rendered and logged.
"""

from __future__ import annotations

import importlib
from datetime import date
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Action, Invoice, Member, Org, utcnow
from app.services.common import audit, jsonable

ACTION_KINDS: tuple[str, ...] = (
    "commit_decision", "call", "reminder", "gst_holdback_notice", "counter_offer",
    "send_plan", "belief_correction", "lender_packet", "dpdp_erasure",
)
ACTION_STATUSES: tuple[str, ...] = (
    "pending", "approved", "rejected", "edited", "executed", "failed", "expired",
)
# Kinds that are only rendered + logged on approval (no handler needed).
RENDER_ON_APPROVE: tuple[str, ...] = ("reminder", "gst_holdback_notice", "counter_offer")
# Kinds that target an invoice and must respect holds (§12.2).
CHASE_KINDS: tuple[str, ...] = ("call", "reminder")
# Every outbound kind: when its payload names an invoice, the hold / do-not-chase / paid guard applies.
OUTBOUND_KINDS: tuple[str, ...] = ("call", "reminder", "counter_offer", "gst_holdback_notice")
# Access needed to see an action of each kind (§18.2). "role:founder" means founders only.
KIND_ACCESS: dict[str, str] = {
    "call": "Invoices", "reminder": "Invoices", "gst_holdback_notice": "Invoices", "send_plan": "Invoices",
    "commit_decision": "Decisions", "counter_offer": "Decisions", "belief_correction": "Decisions",
    "lender_packet": "Bank", "dpdp_erasure": "role:founder",
}


def can_see(member: Optional[Member], action: Action) -> bool:
    """Whether a member's role / access tags allow seeing this action's payload."""
    if member is None:
        return False
    need = KIND_ACCESS.get(action.kind, "Decisions")
    if need.startswith("role:"):
        return member.role == need.split(":", 1)[1]
    from app.api.deps import effective_tags

    return need in effective_tags(member)
DECISIONS: tuple[str, ...] = ("approve", "reject", "edit")


def _scoped_key(org: Org, key: Optional[str]) -> Optional[str]:
    return f"{org.id}:{key}" if key else None


def _expires_on(action: Action) -> Optional[date]:
    raw = (action.payload or {}).get("expires_on")
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        return None


def expire_if_due(session: Session, org: Org, action: Action) -> bool:
    """Mark a pending action expired once org.business_date passes payload.expires_on."""
    exp = _expires_on(action)
    if action.status == "pending" and exp is not None and org.business_date > exp:
        action.status = "expired"
        audit(session, org.id, "system", "action.expired", "action", action.id,
              f"Action {action.kind} expired on {exp.isoformat()}", {"expires_on": exp})
        return True
    return False


def get_action(session: Session, org: Org, action_id: str) -> Action:
    action = session.get(Action, action_id)
    if action is None or action.org_id != org.id:
        raise AppError("not_found", "Action not found", status=404)
    return action


def find_by_key(session: Session, org: Org, idempotency_key: str) -> Optional[Action]:
    return session.scalar(
        select(Action).where(Action.org_id == org.id, Action.idempotency_key == _scoped_key(org, idempotency_key))
    )


def create_action(
    session: Session,
    org: Org,
    kind: str,
    title: str,
    payload: dict[str, Any],
    *,
    actor: str,
    preview: Optional[dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
    ref_type: Optional[str] = None,
    ref_id: Optional[str] = None,
) -> tuple[Action, bool]:
    """Create a pending action; an existing action with the same idempotency key is returned instead.

    Returns (action, created).
    """
    if kind not in ACTION_KINDS:
        raise AppError("invalid_kind", f"Unknown action kind {kind!r}", status=422,
                       details={"allowed": list(ACTION_KINDS)})
    if idempotency_key:
        existing = find_by_key(session, org, idempotency_key)
        if existing is not None:
            return existing, False
    action = Action(
        org_id=org.id,
        kind=kind,
        title=title,
        payload=jsonable(payload),
        preview=jsonable(preview) if preview is not None else None,
        status="pending",
        idempotency_key=_scoped_key(org, idempotency_key),
        ref_type=ref_type,
        ref_id=ref_id,
        created_by=actor,
    )
    session.add(action)
    session.flush()
    audit(session, org.id, actor, "action.created", "action", action.id,
          f"Created {kind} action: {title}",
          {"kind": kind, "payload": payload, "preview": preview, "idempotency_key": idempotency_key})
    return action, True


def _handler_for(kind: str) -> Optional[Callable[..., Any]]:
    """Look up app.services.action_registry handlers lazily; tolerate the module's absence."""
    try:
        module = importlib.import_module("app.services.action_registry")
    except ImportError:
        return None
    loader = getattr(module, "load_handlers", None)
    handlers = loader() if callable(loader) else getattr(module, "ACTION_HANDLERS", None)
    return (handlers or {}).get(kind)


def _assert_not_held(session: Session, action: Action) -> None:
    """Every outbound kind naming an invoice re-checks hold / do-not-chase / paid at approval time (§12.2)."""
    if action.kind not in OUTBOUND_KINDS:
        return
    invoice_id = (action.payload or {}).get("invoice_id")
    if not invoice_id:
        return
    invoice = session.get(Invoice, str(invoice_id))
    if invoice is None or invoice.org_id != action.org_id:
        raise AppError("not_found", "Invoice not found", status=404, details={"invoice_id": invoice_id})
    if invoice.dispute_status in ("on_hold", "disputed"):
        raise AppError("invoice_on_hold", "Invoice is on hold; it cannot be chased", status=409,
                       details={"invoice_id": invoice_id, "hold_reason": invoice.hold_reason})
    from app.services import collections as coll

    coll.assert_chaseable(session, invoice)


def _execute(session: Session, org: Org, action: Action, actor: str, member: Optional[Member] = None,
             memory: Any = None) -> None:
    """Run the registered handler, or render-and-log for message kinds. Never delivers externally."""
    handler = _handler_for(action.kind)
    if handler is not None:
        try:
            # Registry contract: handler(session, org, action, member, memory) -> dict | None
            result = handler(session, org, action, member, memory)
        except AppError:
            raise
        except Exception as exc:  # handler failure is recorded, not swallowed silently
            action.status = "failed"
            action.result = {"error": str(exc)}
            audit(session, org.id, actor, "action.failed", "action", action.id,
                  f"Action {action.kind} failed: {exc}", {"error": str(exc)})
            return
        if action.status == "approved":
            action.status = "executed"
            action.executed_at = utcnow()
        if result is not None and action.result is None:
            action.result = jsonable(result if isinstance(result, dict) else {"result": result})
        audit(session, org.id, actor, "action.executed", "action", action.id,
              f"Executed {action.kind}", {"result": action.result})
        return
    if action.kind in RENDER_ON_APPROVE:
        payload = action.payload or {}
        action.status = "executed"
        action.executed_at = utcnow()
        action.result = {
            "rendered": payload.get("text") or payload.get("message") or action.title,
            "channel_mode": "fixture",
            "delivered": False,
        }
        audit(session, org.id, actor, "action.executed", "action", action.id,
              f"Rendered and logged {action.kind} (not delivered)",
              {"result": action.result, "channel_mode": "fixture"})


def decide(
    session: Session,
    org: Org,
    action: Action,
    decision: str,
    *,
    actor: str,
    reason: Optional[str] = None,
    edits: Optional[dict[str, Any]] = None,
    member: Optional[Member] = None,
    memory: Any = None,
) -> Action:
    """Apply approve / reject / edit. Re-approving an approved/executed action is a no-op (idempotent)."""
    if decision not in DECISIONS:
        raise AppError("invalid_decision", f"decision must be one of {list(DECISIONS)}", status=422)
    if expire_if_due(session, org, action):
        raise AppError("action_expired", "Action has expired", status=409, details={"action_id": action.id})

    if decision == "approve" and action.status in ("approved", "executed"):
        return action  # idempotent repeat
    if decision == "reject" and action.status == "rejected":
        return action
    if action.status != "pending":
        raise AppError("invalid_transition", f"Action is {action.status}; cannot {decision}", status=409,
                       details={"status": action.status})

    if decision == "approve":
        _assert_not_held(session, action)
        action.status = "approved"
        action.decided_by = actor
        action.decided_at = utcnow()
        action.reason = reason
        audit(session, org.id, actor, "action.approved", "action", action.id,
              f"Approved {action.kind}: {action.title}", {"preview": action.preview})
        _execute(session, org, action, actor, member, memory)
    elif decision == "reject":
        action.status = "rejected"
        action.decided_by = actor
        action.decided_at = utcnow()
        action.reason = reason
        audit(session, org.id, actor, "action.rejected", "action", action.id,
              f"Rejected {action.kind}: {action.title}", {"reason": reason})
    else:  # edit -> back to pending with before/after stored
        if not edits:
            raise AppError("invalid_edit", "edit needs a non-empty 'edits' object", status=422)
        if "edit_history" in edits:
            raise AppError("invalid_edit", "edit_history cannot be edited", status=422)
        before = dict(action.payload or {})
        after = {**before, **jsonable(edits)}
        if action.kind in OUTBOUND_KINDS and after.get("invoice_id") and after.get("invoice_id") != before.get("invoice_id"):
            # Re-validate the edited target now, not just at approval.
            _assert_not_held(session, Action(org_id=action.org_id, kind=action.kind, payload=after))
        history = list(before.get("edit_history") or [])
        history.append({"by": actor, "at": utcnow().isoformat(), "before": {k: before.get(k) for k in edits},
                        "after": jsonable(edits), "reason": reason})
        after["edit_history"] = history
        action.payload = after
        action.status = "pending"  # 'edited' returns the action to pending (§12.3)
        action.decided_by = None
        action.decided_at = None
        audit(session, org.id, actor, "action.edited", "action", action.id,
              f"Edited {action.kind}; back to pending",
              {"before": {k: before.get(k) for k in edits}, "after": edits, "reason": reason})
    session.flush()
    return action


def list_actions(session: Session, org: Org, status: Optional[str] = None,
                 kind: Optional[str] = None) -> list[Action]:
    rows = list(session.scalars(
        select(Action).where(Action.org_id == org.id).order_by(Action.created_at.desc(), Action.id)
    ))
    for row in rows:
        expire_if_due(session, org, row)
    if status:
        rows = [r for r in rows if r.status == status]
    if kind:
        rows = [r for r in rows if r.kind == kind]
    return rows


def serialize_action(action: Action, org: Optional[Org] = None) -> dict[str, Any]:
    key = action.idempotency_key
    if key and org is not None and key.startswith(f"{org.id}:"):
        key = key[len(org.id) + 1:]
    return {
        "id": action.id,
        "kind": action.kind,
        "title": action.title,
        "status": action.status,
        "payload": action.payload or {},
        "preview": action.preview,
        "idempotency_key": key,
        "ref_type": action.ref_type,
        "ref_id": action.ref_id,
        "created_by": action.created_by,
        "decided_by": action.decided_by,
        "decided_at": action.decided_at.isoformat() if action.decided_at else None,
        "reason": action.reason,
        "result": action.result,
        "executed_at": action.executed_at.isoformat() if action.executed_at else None,
        "created_at": action.created_at.isoformat() if action.created_at else None,
    }
