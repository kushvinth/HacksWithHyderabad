"""Privacy (§18.4, DPDP): consent record/withdraw and two-step erasure via a `dpdp_erasure` action.

Step 1 creates a pending `dpdp_erasure` action (org -> erasure_pending). Step 2 (approval, either via the
generic actions decide endpoint or POST /erasure with confirm) hard-deletes both memory banks, deletes the
org's rows and blobs, then writes a post-delete zero-hit audit. The org row stays as an 'erased' tombstone
and audit_log rows are kept as the compliance record with their payloads scrubbed (action, time, ids only);
users left with no membership are anonymised.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import delete, func, null, select, update
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Action, AuditLog, AuthSession, Base, Consent, Member, Org, User
from app.memory.port import MemoryUnavailable, knowledge_bank_id, memory_bank_id
from app.services.common import audit

PURPOSES = ("financial_data", "voice_notes")
ERASURE_KEY = "dpdp_erasure"
KEPT_TABLES = ("orgs", "users", "audit_log")
ERASED_USER_NAME = "Erased user"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def consent_view(c: Consent) -> dict[str, Any]:
    return {"id": c.id, "user_id": c.user_id, "purpose": c.purpose, "text_version": c.text_version,
            "granted_at": c.granted_at.isoformat() if c.granted_at else None,
            "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else None,
            "active": c.withdrawn_at is None}


def record_consent(
    session: Session, org: Org, user_id: str, purpose: str, granted: bool = True, text_version: str = "v1",
) -> dict[str, Any]:
    """Grant (new row) or withdraw (stamp withdrawn_at on active rows) a consent purpose."""
    if purpose not in PURPOSES:
        raise AppError("validation_error", f"purpose must be one of {PURPOSES}", status=422)
    active = session.scalars(select(Consent).where(
        Consent.org_id == org.id, Consent.user_id == user_id, Consent.purpose == purpose,
        Consent.withdrawn_at.is_(None),
    )).all()
    if granted:
        row = active[0] if active else Consent(org_id=org.id, user_id=user_id, purpose=purpose,
                                               text_version=text_version)
        if not active:
            session.add(row)
            session.flush()
        audit(session, org.id, user_id, "consent.grant", "consent", row.id, f"Consent granted: {purpose}",
              {"purpose": purpose, "text_version": text_version})
        return {"consent": consent_view(row), "items": [consent_view(row)]}
    if not active:
        raise AppError("not_found", f"No active {purpose} consent to withdraw", status=404)
    now = _now()
    for row in active:
        row.withdrawn_at = now
    session.flush()
    audit(session, org.id, user_id, "consent.withdraw", "consent", active[0].id, f"Consent withdrawn: {purpose}",
          {"purpose": purpose})
    return {"consent": consent_view(active[0]), "items": [consent_view(r) for r in active]}


def list_consents(session: Session, org: Org) -> list[dict[str, Any]]:
    rows = session.scalars(select(Consent).where(Consent.org_id == org.id).order_by(Consent.granted_at))
    return [consent_view(c) for c in rows]


def _action_view(a: Action) -> dict[str, Any]:
    return {"id": a.id, "kind": a.kind, "status": a.status, "title": a.title, "payload": a.payload,
            "result": a.result}


def request_erasure(session: Session, org: Org, member: Member, blob_dir: str) -> dict[str, Any]:
    """Step 1: create (or return) the pending dpdp_erasure action. Founder only (checked by the router)."""
    key = f"{org.id}:{ERASURE_KEY}"
    action = session.scalar(select(Action).where(Action.idempotency_key == key))
    if action is not None and action.status in ("pending", "approved"):
        return {"action": _action_view(action), "created": False, "org_status": org.status}
    if action is not None:  # an earlier rejected/failed request: retire its key so a new one can be made
        action.idempotency_key = f"{key}:{action.id}"
        session.flush()
    action = Action(
        org_id=org.id, kind="dpdp_erasure", title=f"Erase all data for {org.name}",
        payload={"org_id": org.id, "banks": [memory_bank_id(org.id), knowledge_bank_id(org.id)],
                 "blob_dir": str(blob_dir)},
        preview={"deletes": ["memory bank", "knowledge bank", "all organisation records", "uploaded files"],
                 "irreversible": True},
        status="pending", idempotency_key=key, ref_type="org", ref_id=org.id, created_by=member.user_id,
    )
    session.add(action)
    org.status = "erasure_pending"
    session.flush()
    audit(session, org.id, member.user_id, "erasure.request", "action", action.id,
          "DPDP erasure requested; awaiting approval", {"banks": action.payload["banks"]})
    return {"action": _action_view(action), "created": True, "org_status": org.status}


def _org_tables() -> list[Any]:
    return [t for t in reversed(Base.metadata.sorted_tables) if "org_id" in t.c and t.name not in KEPT_TABLES]


def execute_erasure(
    session: Session, org: Org, action: Action, member: Optional[Member], memory: Any,
) -> dict[str, Any]:
    """Step 2: delete both banks, the org's rows and blobs, then verify zero hits and audit it."""
    if org.status == "erased":
        return {"erased": True, "already": True}
    if member is not None and member.role != "founder":
        raise AppError("forbidden", "Only a founder can approve erasure", status=403)
    banks = [org.memory_bank_id or memory_bank_id(org.id), org.knowledge_bank_id or knowledge_bank_id(org.id)]
    probe = org.name
    try:
        for bank in banks:
            memory.delete_bank(bank)
    except MemoryUnavailable as exc:
        raise AppError("memory_unavailable", "Memory is unavailable; erasure not started", status=503) from exc

    member_user_ids = set(session.scalars(select(Member.user_id).where(Member.org_id == org.id)))
    deleted: dict[str, int] = {}
    for table in _org_tables():
        stmt = delete(table).where(table.c.org_id == org.id)
        if table.name == "actions":
            stmt = stmt.where(table.c.id != action.id)
        res = session.execute(stmt)
        if res.rowcount:
            deleted[table.name] = int(res.rowcount)

    blob_dir = (action.payload or {}).get("blob_dir")
    blobs_removed = False
    if blob_dir:
        org_dir = Path(blob_dir) / org.id
        if org_dir.exists():
            shutil.rmtree(org_dir, ignore_errors=True)
            blobs_removed = True

    # The compliance trail keeps only action, time and ids: scrub every audit row's payload and summary.
    scrubbed = session.execute(
        update(AuditLog).where(AuditLog.org_id == org.id)
        .values(data=null(), summary="[erased]")
    ).rowcount or 0
    # Users with no membership left are anonymised (name, email, phone) and their sessions revoked.
    anonymised = 0
    for uid in member_user_ids:
        still_member = session.scalar(select(func.count()).select_from(Member).where(Member.user_id == uid))
        if still_member:
            continue
        user = session.get(User, uid)
        if user is not None:
            user.name, user.email, user.phone = ERASED_USER_NAME, None, None
            anonymised += 1
        session.execute(update(AuthSession).where(AuthSession.user_id == uid, AuthSession.revoked_at.is_(None))
                        .values(revoked_at=_now()))
    session.flush()

    try:
        recall_hits = len(memory.recall(banks[0], probe))
        kb_hits = len(memory.kb_search(banks[1], probe))
    except MemoryUnavailable:
        recall_hits = kb_hits = -1
    remaining = {}
    raw_audit = int(session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.org_id == org.id, AuditLog.data.is_not(None))) or 0)
    if raw_audit:
        remaining["audit_log"] = raw_audit
    named_users = [uid for uid in member_user_ids
                   if (u := session.get(User, uid)) is not None and u.name != ERASED_USER_NAME
                   and not session.scalar(select(func.count()).select_from(Member).where(Member.user_id == uid))]
    if named_users:
        remaining["users"] = len(named_users)
    for table in _org_tables():
        stmt = select(func.count()).select_from(table).where(table.c.org_id == org.id)
        if table.name == "actions":
            stmt = stmt.where(table.c.id != action.id)
        n = int(session.scalar(stmt) or 0)
        if n:
            remaining[table.name] = n

    org.name = "Erased organisation"
    org.slug = ""
    org.profile = {}
    org.status = "erased"
    action.payload = {"org_id": org.id, "banks": banks}
    session.flush()
    verified = recall_hits == 0 and kb_hits == 0 and not remaining
    actor = member.user_id if member is not None else "system"
    audit(session, org.id, actor, "erasure.verified" if verified else "erasure.unverified", "org", org.id,
          "DPDP erasure complete: post-delete check found zero hits" if verified
          else "DPDP erasure ran but the post-delete check found remaining data",
          {"banks_deleted": banks, "rows_deleted": deleted, "blobs_removed": blobs_removed,
           "recall_hits": recall_hits, "kb_hits": kb_hits, "rows_remaining": remaining,
           "audit_rows_scrubbed": int(scrubbed), "users_anonymised": anonymised})
    return {"erased": True, "verified": verified, "recall_hits": recall_hits, "kb_hits": kb_hits,
            "rows_deleted": deleted, "rows_remaining": remaining, "blobs_removed": blobs_removed,
            "audit_rows_scrubbed": int(scrubbed), "users_anonymised": anonymised}


def confirm_erasure(
    session: Session, org: Org, member: Member, memory: Any, action_id: str,
) -> dict[str, Any]:
    """Approve and execute a pending dpdp_erasure action (the second step)."""
    action = session.get(Action, action_id)
    if action is None or action.org_id != org.id or action.kind != "dpdp_erasure":
        raise AppError("not_found", "Erasure request not found", status=404)
    if action.status not in ("pending", "approved"):
        raise AppError("invalid_state", f"Erasure request is {action.status}", status=409)
    action.status = "approved"
    action.decided_by = member.user_id
    action.decided_at = _now()
    result = execute_erasure(session, org, action, member, memory)
    action.status = "executed"
    action.executed_at = _now()
    action.result = result
    session.flush()
    return {"action": _action_view(action), "result": result}


def _register() -> None:
    """Register the dpdp_erasure handler with the actions registry when that module exists."""
    try:
        from app.services import action_registry
    except ImportError:
        return
    action_registry.ACTION_HANDLERS["dpdp_erasure"] = execute_erasure


_register()

__all__ = ["record_consent", "list_consents", "request_erasure", "execute_erasure", "confirm_erasure"]
