"""Memory read paths, belief cards, timelines and corrections (§11.6, §11.8, §13.1).

Every read degrades: if Hindsight is slow or down the answer comes from Postgres records and is
labelled `source: "records"` with memory_status 'degraded'. No decision ever blocks on memory.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import (
    Action,
    Correction,
    Counterparty,
    Decision,
    Member,
    MemoryLink,
    MemoryOutbox,
    Org,
    PaymentProfile,
    Promise,
    User,
    utcnow,
)
from app.memory import templates as T
from app.memory.port import MemoryHit, MemoryPort, MemoryUnavailable
from app.services.common import add_feed, audit, enqueue_memory, jsonable, memory_status, notify
from app.services.action_registry import register

CITATION_TYPES = ["world", "experience", "observation"]
FOUNDER_ROLES = ("founder", "admin")
CORRECTOR_ROLES = ("founder", "admin", "ca")
PROFILE_FIELDS = (
    "median_delay_days", "p75_delay_days", "condition_document",
    "delay_with_document", "delay_without_document", "statement",
)


# -- lens --------------------------------------------------------------------
def lens_for(member: Optional[Member]) -> str:
    """CA members read through the CA lens; everyone else through the founder lens (§13.1)."""
    return "ca" if member is not None and member.role == "ca" else "founder"


def recall_filter(cp_tags: list[str], lens: str) -> tuple[list[str], str]:
    """Tags + tags_match for a lens. Founder: cp tags any_strict. CA: cp + role:ca, all_strict."""
    tags = [t if t.startswith("cp:") else f"cp:{t}" for t in cp_tags]
    if lens == "ca":
        return tags + ["role:ca"], "all_strict"
    return tags, "any_strict"


def _read_timeout(memory: Any) -> float:
    return float(getattr(memory, "read_timeout", 2.0) or 2.0)


def _status(session: Session, org: Org, memory: MemoryPort, failed: bool) -> str:
    return "degraded" if failed else memory_status(session, org, memory)


def _hit_dict(h: MemoryHit) -> dict[str, Any]:
    return {
        "source": "hindsight",
        "memory_id": h.id,
        "text": h.text,
        "type": h.type,
        "occurred": h.occurred_start,
        "document_id": h.document_id,
        "proof_count": h.proof_count,
        "tags": list(h.tags),
    }


def _num(x: Any) -> Any:
    if x is None:
        return None
    d = Decimal(str(x))
    return int(d) if d == d.to_integral_value() else str(d.normalize())


# -- lookups -----------------------------------------------------------------
def get_counterparty(session: Session, org: Org, cp_ref: str) -> Counterparty:
    """By id or tag, scoped to the org (404 otherwise — never leaks other orgs)."""
    cp = session.scalar(
        select(Counterparty).where(
            Counterparty.org_id == org.id, or_(Counterparty.id == cp_ref, Counterparty.tag == cp_ref)
        )
    )
    if cp is None:
        raise AppError("not_found", "Counterparty not found", status=404)
    return cp


def active_profile(session: Session, org: Org, cp_id: str) -> Optional[PaymentProfile]:
    return session.scalar(
        select(PaymentProfile)
        .where(PaymentProfile.org_id == org.id, PaymentProfile.counterparty_id == cp_id, PaymentProfile.status == "active")
        .order_by(PaymentProfile.version.desc())
    )


def profile_versions(session: Session, org: Org, cp_id: str) -> list[PaymentProfile]:
    return list(
        session.scalars(
            select(PaymentProfile)
            .where(PaymentProfile.org_id == org.id, PaymentProfile.counterparty_id == cp_id)
            .order_by(PaymentProfile.version.desc())
        )
    )


def profile_dict(p: Optional[PaymentProfile]) -> Optional[dict[str, Any]]:
    if p is None:
        return None
    return {
        "id": p.id,
        "version": p.version,
        "status": p.status,
        "source": p.source,
        "median_delay_days": _num(p.median_delay_days),
        "p75_delay_days": _num(p.p75_delay_days),
        "condition_document": p.condition_document,
        "delay_with_document": _num(p.delay_with_document),
        "delay_without_document": _num(p.delay_without_document),
        "statement": p.statement or profile_statement(p),
        "confidence": p.confidence,
        "drift": p.drift,
        "sample": p.sample or [],
        "replaces_id": p.replaces_id,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def profile_statement(p: PaymentProfile) -> str:
    if p.condition_document:
        return (
            f"Pays about {_num(p.delay_with_document)} days late with {p.condition_document}, "
            f"{_num(p.delay_without_document)} days without it."
        )
    if p.median_delay_days is not None:
        return f"Usually pays {_num(p.median_delay_days)} days after the due date."
    return "Not enough payment history yet."


# -- citations (§11.6 row 1) ---------------------------------------------------
def records_citations(session: Session, org: Org, cp_ids: list[str]) -> list[dict[str, Any]]:
    """Fallback: active profile samples + past decisions, labelled 'from records'."""
    out: list[dict[str, Any]] = []
    for cp_id in cp_ids:
        prof = active_profile(session, org, cp_id)
        for s in (prof.sample if prof else []) or []:
            if isinstance(s, dict):
                text = f"Invoice {s.get('invoice_id')} paid {s.get('delay', s.get('delay_days', '?'))} days after due date"
            else:
                text = f"Invoice {s}"
            out.append({"source": "records", "label": "from records", "memory_id": None, "text": text,
                        "occurred": s.get("paid_date") if isinstance(s, dict) else None})
        decisions = session.scalars(
            select(Decision).where(Decision.org_id == org.id, Decision.counterparty_id == cp_id).limit(5)
        )
        for d in decisions:
            out.append({"source": "records", "label": "from records", "memory_id": None, "decision_id": d.id,
                        "text": f"Past decision: {d.title} ({d.status})", "occurred": None})
    return out


def citations(
    session: Session,
    org: Org,
    memory: MemoryPort,
    cp_tags: list[str],
    query: str,
    lens: str = "founder",
    cp_ids: Optional[list[str]] = None,
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Recall memories for counterparties (tags_match any_strict / CA all_strict) with a records fallback."""
    tags, match = recall_filter(cp_tags, lens)
    failed = False
    hits: list[MemoryHit] = []
    try:
        hits = memory.recall(
            org.memory_bank_id or f"msme:{org.id}", query, tags=tags, tags_match=match,
            types=CITATION_TYPES, max_tokens=max_tokens, timeout=_read_timeout(memory),
        )
    except MemoryUnavailable:
        failed = True
    if hits:
        items = [_hit_dict(h) for h in hits]
        source = "hindsight"
    else:
        if cp_ids is None:
            cp_ids = [
                c.id for c in session.scalars(
                    select(Counterparty).where(Counterparty.org_id == org.id,
                                               Counterparty.tag.in_([t.split(":", 1)[-1] for t in cp_tags]))
                )
            ]
        items = records_citations(session, org, cp_ids)
        source = "records"
    return {"citations": items, "source": source, "lens": lens, "memory_status": _status(session, org, memory, failed)}


# -- belief card (§11.6 row 2) -------------------------------------------------
def belief_card(session: Session, org: Org, memory: MemoryPort, cp_ref: str, lens: str = "founder") -> dict[str, Any]:
    cp = get_counterparty(session, org, cp_ref)
    tags, match = recall_filter([cp.tag], lens)
    bank = org.memory_bank_id or f"msme:{org.id}"
    failed = False
    observations: list[MemoryHit] = []
    history: list[dict[str, Any]] = []
    try:
        observations = memory.recall(
            bank, f"How does {cp.name} pay? What do we believe about {cp.name}?",
            tags=tags, tags_match=match, types=["observation"], max_tokens=2048, timeout=_read_timeout(memory),
        )
        if observations:
            history = memory.memory_history(bank, observations[0].id)
    except MemoryUnavailable:
        failed = True
    prof = active_profile(session, org, cp.id)
    all_versions = profile_versions(session, org, cp.id)
    versions = [profile_dict(p) for p in all_versions]
    versions_history = [
        {"version": p.version, "statement": p.statement or profile_statement(p), "status": p.status,
         "source": p.source, "created_at": p.created_at.isoformat() if p.created_at else None}
        for p in sorted(all_versions, key=lambda x: x.version)
    ]
    if observations:
        top = observations[0]
        belief = {
            "source": "hindsight", "label": "from memory", "statement": top.text or "", "memory_id": top.id,
            "proof_count": top.proof_count or 0, "occurred": top.occurred_start,
        }
    else:
        belief = {
            "source": "records", "label": "from records",
            "statement": (prof.statement or profile_statement(prof)) if prof else "Not enough payment history yet.",
            "memory_id": None, "proof_count": len(prof.sample or []) if prof else 0, "occurred": None,
        }
    return {
        "counterparty": {"id": cp.id, "name": cp.name, "tag": cp.tag, "kind": cp.kind,
                         "gst_holdback": cp.gst_holdback, "do_not_chase": cp.do_not_chase},
        "lens": lens,
        "belief": belief,
        "observations": [_hit_dict(h) for h in observations],
        "history": jsonable(history),
        "profile": profile_dict(prof),
        "versions": versions,
        "versions_history": versions_history,
        "memory_status": _status(session, org, memory, failed),
    }


# -- timeline ------------------------------------------------------------------
def _when(x: Any) -> str:
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, date):
        return x.isoformat()
    return str(x or "")


def timeline(session: Session, org: Org, memory: MemoryPort, cp_ref: str, lens: str = "founder") -> dict[str, Any]:
    """How the belief about a counterparty was learned: profile versions, promises, corrections, memories."""
    cp = get_counterparty(session, org, cp_ref)
    entries: list[dict[str, Any]] = []
    for p in profile_versions(session, org, cp.id):
        entries.append({"at": _when(p.created_at), "kind": "profile_version", "title": f"Profile v{p.version} ({p.source})",
                        "detail": p.statement or profile_statement(p), "ref_id": p.id, "drift": p.drift})
    for pr in session.scalars(select(Promise).where(Promise.org_id == org.id, Promise.counterparty_id == cp.id)):
        entries.append({"at": _when(pr.created_at), "kind": "promise", "title": f"Promised {pr.promised_date.isoformat()} ({pr.status})",
                        "detail": pr.note, "ref_id": pr.id})
    profile_ids = [p.id for p in profile_versions(session, org, cp.id)]
    for c in session.scalars(
        select(Correction).where(Correction.org_id == org.id, Correction.target_id.in_([cp.id, *profile_ids]))
    ):
        entries.append({"at": _when(c.created_at), "kind": "correction", "title": f"Corrected by {c.by_role}",
                        "detail": c.reason, "ref_id": c.id, "hindsight_action": c.hindsight_action})
    cp_tag = f"cp:{cp.tag}"
    for row in session.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == org.id).order_by(MemoryOutbox.created_at)):
        if cp_tag in (row.tags or []) and (lens != "ca" or "role:ca" in (row.tags or [])):
            entries.append({"at": row.timestamp or _when(row.created_at), "kind": "memory_write", "title": f"{row.op} {row.document_id}",
                            "detail": row.content[:300], "ref_id": row.id, "status": row.status})
    tags, match = recall_filter([cp.tag], lens)
    failed = False
    try:
        hits = memory.recall(org.memory_bank_id or f"msme:{org.id}", cp.name, tags=tags, tags_match=match,
                             types=CITATION_TYPES, max_tokens=4096, timeout=_read_timeout(memory))
    except MemoryUnavailable:
        hits, failed = [], True
    for h in hits:
        entries.append({"at": h.occurred_start or "", "kind": "memory", "title": h.type, "detail": h.text,
                        "ref_id": h.id, "document_id": h.document_id})
    entries.sort(key=lambda e: str(e.get("at") or ""))
    return {"counterparty": {"id": cp.id, "name": cp.name, "tag": cp.tag}, "lens": lens, "entries": entries,
            "memory_status": _status(session, org, memory, failed)}


# -- corrections (§11.8) ---------------------------------------------------------
def _other_audience(session: Session, org: Org, by_role: str) -> list[Member]:
    roles = ("ca",) if by_role in FOUNDER_ROLES else FOUNDER_ROLES
    return list(session.scalars(select(Member).where(Member.org_id == org.id, Member.status == "active", Member.role.in_(roles))))


def _dec(x: Any) -> Optional[Decimal]:
    if x is None or x == "":
        return None
    if isinstance(x, float):
        x = repr(x)
    return Decimal(str(x))


def _memory_in_org_bank(session: Session, org: Org, memory: Optional[MemoryPort], memory_id: str) -> bool:
    """A memory_id may be corrected only if it is one of this org's memories: a memory_links row, else the
    org's own bank knows it. When memory cannot be asked (down / no adapter) the correction is accepted and
    the outbox settles it; an unknown id then dead-letters at once instead of retrying."""
    if session.scalar(select(MemoryLink.id).where(MemoryLink.org_id == org.id, MemoryLink.memory_id == memory_id)):
        return True
    if memory is None:
        return True
    bank = org.memory_bank_id or f"msme:{org.id}"
    try:
        if memory.memory_history(bank, memory_id):
            return True
        exists = getattr(memory, "memory_exists", None)
        if exists is None:
            return False
        found = exists(bank, memory_id)
        return True if found is None else bool(found)
    except MemoryUnavailable:
        return True


def apply_correction(
    session: Session,
    org: Org,
    member: Member,
    user: Optional[User],
    body: dict[str, Any],
    memory: Optional[MemoryPort] = None,
) -> dict[str, Any]:
    """Correct a belief: corrections row, profile/holdback version, curate-or-retain outbox, notify (§11.8)."""
    if member.role not in CORRECTOR_ROLES:
        raise AppError("forbidden", "Only the founder, an admin or the CA can correct a belief", status=403)
    target_type = body.get("target_type") or "payment_profile"
    if target_type not in ("payment_profile", "gst_holdback", "memory"):
        raise AppError("invalid_target", f"Unknown correction target {target_type!r}", status=422)
    reason = (body.get("reason") or "").strip()
    if not reason:
        raise AppError("reason_required", "A correction needs a reason", status=422)
    kind = body.get("kind") or ("wrong" if body.get("memory_id") else "changed")
    if kind not in ("wrong", "changed"):
        raise AppError("invalid_kind", "kind must be 'wrong' or 'changed'", status=422)
    new: dict[str, Any] = dict(body.get("new") or {})
    by_role = "ca" if member.role == "ca" else "founder"
    by_name = (user.name if user else None) or member.display_name or by_role.title()
    cp: Optional[Counterparty] = None
    if body.get("counterparty_id"):
        cp = get_counterparty(session, org, str(body["counterparty_id"]))
    if target_type in ("payment_profile", "gst_holdback") and cp is None:
        raise AppError("counterparty_required", "counterparty_id is required for this correction", status=422)
    if target_type == "memory" and not body.get("memory_id"):
        raise AppError("memory_id_required", "memory_id is required to correct a memory", status=422)
    if body.get("memory_id") and not _memory_in_org_bank(session, org, memory, str(body["memory_id"])):
        raise AppError("not_found", "Memory not found in this organisation's memory", status=404,
                       details={"memory_id": body["memory_id"]})

    old: dict[str, Any] = {}
    target_id = str(body.get("memory_id") or (cp.id if cp else ""))
    new_profile: Optional[PaymentProfile] = None
    if target_type == "payment_profile" and cp is not None:
        prev = active_profile(session, org, cp.id)
        old = profile_dict(prev) or {}
        new_profile = PaymentProfile(
            org_id=org.id, counterparty_id=cp.id, version=(prev.version + 1) if prev else 1,
            status="active", replaces_id=prev.id if prev else None,
            source="ca_corrected" if by_role == "ca" else "owner_set",
            sample=list(prev.sample or []) if prev else [], drift=prev.drift if prev else None,
            confidence=prev.confidence if prev else None,
        )
        for f in PROFILE_FIELDS:
            val = new[f] if f in new else (getattr(prev, f) if prev else None)
            if f in ("statement", "condition_document"):
                setattr(new_profile, f, val)
            else:
                setattr(new_profile, f, _dec(val))
        if prev is not None:
            prev.status = "replaced"
        session.add(new_profile)
        session.flush()
        target_id = new_profile.id
    elif target_type == "gst_holdback" and cp is not None:
        value = new.get("gst_holdback")
        if value not in ("none", "recommended", "hard_hold", "verify_gstin"):
            raise AppError("invalid_holdback", "new.gst_holdback must be none/recommended/hard_hold/verify_gstin", status=422)
        old = {"gst_holdback": cp.gst_holdback}
        cp.gst_holdback = value
        target_id = cp.id

    corr = Correction(
        org_id=org.id, target_type=target_type, target_id=target_id, by_role=by_role,
        by_user_id=user.id if user else None, old=jsonable(old), new=jsonable(new), reason=reason,
    )
    session.add(corr)
    session.flush()

    # Memory: curate a wrong memory, or retain a dated correction when behaviour genuinely changed.
    outbox_row: Optional[MemoryOutbox]
    if kind == "wrong" and body.get("memory_id"):
        text = new.get("memory_text")
        outbox_row = enqueue_memory(
            session, org, "curate", T.correction_document_id(corr.id), text or "", None, org.business_date, [],
            {"memory_id": body["memory_id"], "state": None if text else "invalidated", "reason": reason,
             "correction_id": corr.id},
        )
        corr.hindsight_action = "curate"
    else:
        record_kinds = ["statutory_risk", "counterparty_behavior"] if target_type == "gst_holdback" else ["counterparty_behavior"]
        new_desc = new.get("statement") or new.get("memory_text") or ", ".join(f"{k}={v}" for k, v in new.items()) or "updated"
        old_desc = (old.get("statement") if isinstance(old, dict) else None) or ", ".join(
            f"{k}={old.get(k)}" for k in new if k in old) or "previous belief"
        doc = T.correction(
            correction_id=corr.id, on=org.business_date, by_role=by_role, by_name=by_name,
            subject=f"{cp.name if cp else 'a memory'} ({target_type.replace('_', ' ')})",
            old=str(old_desc), new=str(new_desc), reason=reason, record_kinds=record_kinds,
            cp_tag=cp.tag if cp else None,
        )
        outbox_row = T.enqueue_doc(session, org, doc)
        corr.hindsight_action = "retain"

    action = Action(
        org_id=org.id, kind="belief_correction", title=f"Belief correction by {by_role}",
        payload=jsonable({**body, "correction_id": corr.id}), status="executed",
        ref_type="correction", ref_id=corr.id, created_by=user.id if user else None,
        decided_by=user.id if user else None, decided_at=utcnow(), executed_at=utcnow(), reason=reason,
    )
    session.add(action)

    subject = cp.name if cp else "a memory"
    add_feed(session, org.id, "memory", f"{by_name} corrected what we believe about {subject}", reason,
             ref_type="correction", ref_id=corr.id)
    for m in _other_audience(session, org, by_role):
        notify(session, org.id, m.user_id, f"{by_name} corrected what we believe about {subject}", reason,
               ref_type="correction", ref_id=corr.id)
    audit(session, org.id, user.id if user else member.id, "correction.create", "correction", corr.id,
          f"{by_role} corrected {target_type} for {subject}",
          data={"old": old, "new": new, "reason": reason, "hindsight_action": corr.hindsight_action})
    session.flush()
    return {
        "correction": {
            "id": corr.id, "target_type": corr.target_type, "target_id": corr.target_id, "by_role": by_role,
            "old": corr.old, "new": corr.new, "reason": reason, "hindsight_action": corr.hindsight_action,
        },
        "profile": profile_dict(new_profile),
        "outbox_id": outbox_row.id if outbox_row is not None else None,
        "action_id": action.id,
        "memory_status": "syncing",
    }


@register("belief_correction")
def _belief_correction_handler(session: Session, org: Org, action: Action, member: Optional[Member], memory: Any) -> Optional[dict]:
    """Approval-path handler: apply a pending belief_correction action once."""
    if (action.result or {}).get("correction_id") or member is None:
        return action.result
    user = session.get(User, member.user_id)
    result = apply_correction(session, org, member, user, dict(action.payload or {}), memory)
    return {"correction_id": result["correction"]["id"]}


# -- status ----------------------------------------------------------------------
def memory_status_detail(session: Session, org: Org, memory: MemoryPort) -> dict[str, Any]:
    counts = dict(
        session.execute(
            select(MemoryOutbox.status, func.count()).where(MemoryOutbox.org_id == org.id).group_by(MemoryOutbox.status)
        ).all()
    )
    last_err = session.scalar(
        select(MemoryOutbox.last_error)
        .where(MemoryOutbox.org_id == org.id, MemoryOutbox.last_error.is_not(None))
        .order_by(MemoryOutbox.updated_at.desc())
    )
    status = memory_status(session, org, memory)
    banner = {
        "degraded": "Past-decision memory temporarily unavailable",
        "syncing": "Syncing to memory",
    }.get(status)
    pending = sum(int(counts.get(s, 0)) for s in ("queued", "leased", "sent", "retry_wait"))
    return {
        "memory_status": status,
        "banner": banner,
        "memory_bank_id": org.memory_bank_id,
        "knowledge_bank_id": org.knowledge_bank_id,
        "outbox": {s: int(counts.get(s, 0)) for s in ("queued", "leased", "sent", "retry_wait", "confirmed", "dead")},
        "pending": pending,
        "dead": int(counts.get("dead", 0)),
        "last_error": last_err,
    }


__all__ = [
    "lens_for", "recall_filter", "citations", "records_citations", "belief_card", "timeline",
    "apply_correction", "memory_status_detail", "get_counterparty", "active_profile", "profile_dict",
]
