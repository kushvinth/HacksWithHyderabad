"""Level 2 pre-mortem and Level 3 two-posture regret panel (§10.6, §11.7, §17.2).

The LLM (Hindsight reflect) only writes prose. Every figure it mentions that the engine did not
produce is flagged as unverified. Results live in deep_reviews and are never retained into memory.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.errors import AppError
from app.db.models import Decision, DecisionExpectation, DeepReview, Org, utcnow
from app.memory.port import MemoryPort, MemoryUnavailable
from app.services.common import audit, jsonable

PREMORTEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "failure_modes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "explanation": {"type": "string"},
                    "memory_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "explanation"],
            },
        },
        "summary": {"type": "string"},
    },
    "required": ["failure_modes"],
}

POSTURE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "stance": {"type": "string"},
        "argument": {"type": "string"},
        "memory_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["argument"],
}

POSTURES = (
    ("liquidity_guardian", "Liquidity Guardian",
     "Take the posture of a Liquidity Guardian: if this goes wrong, do we survive? "),
    ("growth_operator", "Growth Operator",
     "Take the posture of a Growth Operator: what does refusing an anchor customer cost? "),
)

_NUM_RE = re.compile(r"(?<![\w.])(?:₹|rs\.?\s*|inr\s*)?(-?\d[\d,]*(?:\.\d+)?)\s*(%|l\b|lakh|cr\b|crore|k\b)?",
                     re.IGNORECASE)


# --------------------------------------------------------------------------- figures
def _to_dec(raw: str) -> Optional[Decimal]:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def extract_figures(text: str) -> list[tuple[str, Decimal]]:
    """(surface text, value) for each figure; lakh/crore/K/% scaled, small bare integers skipped."""
    out: list[tuple[str, Decimal]] = []
    for m in _NUM_RE.finditer(text or ""):
        value = _to_dec(m.group(1))
        if value is None:
            continue
        unit = (m.group(2) or "").lower()
        if unit in ("l", "lakh"):
            value *= Decimal(100000)
        elif unit in ("cr", "crore"):
            value *= Decimal(10000000)
        elif unit == "k":
            value *= Decimal(1000)
        elif unit == "%":
            value = value / Decimal(100)
        elif abs(value) < 100 and "." not in m.group(1):
            continue  # day counts, list indices: too ambiguous to flag
        out.append((m.group(0).strip(), value))
    return out


def engine_figures(context: Any) -> set[Decimal]:
    """Every number that appears anywhere in the engine output (strings and numbers, recursively)."""
    found: set[Decimal] = set()

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, bool) or v is None:
            return
        elif isinstance(v, (int, Decimal)):
            found.add(Decimal(v))
        elif isinstance(v, float):
            found.add(Decimal(str(v)))
        elif isinstance(v, str):
            for _, val in extract_figures(v):
                found.add(val)
            d = _to_dec(v)
            if d is not None:
                found.add(d)

    walk(context)
    extra = set()
    for f in found:
        extra.add(-f)
        if 0 < abs(f) < 1:
            extra.add(f * 100)  # rates may appear as percentages
    return found | extra


def _matches(value: Decimal, known: set[Decimal]) -> bool:
    for k in known:
        if k == value:
            return True
        # compact formats (₹5.5L) are rounded: accept within 1% for large amounts
        if abs(k) >= 1000 and abs(value - k) <= abs(k) * Decimal("0.01"):
            return True
    return False


def unverified_figures(text: str, context: Any) -> list[str]:
    known = engine_figures(context)
    return [surface for surface, value in extract_figures(text) if not _matches(value, known)]


# --------------------------------------------------------------------------- service
def enqueue_deep_review(
    session: Session,
    org: Org,
    actor: str,
    *,
    decision_id: Optional[str] = None,
    question: Optional[str] = None,
    level: int = 2,
) -> DeepReview:
    if level not in (2, 3):
        raise AppError("invalid_level", "Deep review level must be 2 or 3", status=422)
    if decision_id is None and not question:
        raise AppError("invalid_request", "decision_id or question is required", status=422)
    if decision_id is not None:
        dec = session.get(Decision, decision_id)
        if dec is None or dec.org_id != org.id:
            raise AppError("not_found", "Decision not found", status=404)
    row = DeepReview(org_id=org.id, decision_id=decision_id, question=question, level=level, status="queued")
    session.add(row)
    session.flush()
    audit(session, org.id, actor, "deep_review.enqueue", "deep_review", row.id,
          f"Level {level} deep review queued", {"decision_id": decision_id})
    return row


def _decision_context(session: Session, org: Org, review: DeepReview) -> tuple[str, dict[str, Any]]:
    """Human-readable context + the engine output dict used for figure verification."""
    engine: dict[str, Any] = {"org": {"floor_days": org.floor_days, "fixed_monthly_outflow": org.fixed_monthly_outflow,
                                      "credit_line_apr": org.credit_line_apr}}
    title = review.question or ""
    if review.decision_id:
        dec = session.get(Decision, review.decision_id)
        if dec is not None:
            title = dec.title
            engine["inputs"] = dec.inputs or {}
            engine["evaluation"] = dec.evaluation or {}
            exp = session.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == dec.id))
            if exp is not None:
                engine["projected"] = exp.projected or {}
                engine["assumptions"] = exp.assumptions or []
    engine = jsonable(engine)
    lines = [f"Decision under review: {title}", "Engine output (authoritative numbers; do not invent others):"]
    for k, v in engine.items():
        lines.append(f"- {k}: {v}")
    return "\n".join(lines), engine


def _fault_line(engine: dict[str, Any]) -> Optional[dict[str, Any]]:
    ev = engine.get("evaluation") or {}
    fl = ev.get("fault_line") if isinstance(ev, dict) else None
    return fl if isinstance(fl, dict) else None


LEASE_MARGIN_S = 60


def _claim(session: Session, review: DeepReview, timeout: float) -> Optional[tuple[str, str, Any]]:
    """queued -> running with a lease (§4 leasing). Returns (bank, context, engine) or None if the org is gone."""
    org = session.get(Org, review.org_id)
    if org is None:
        review.status, review.last_error = "failed", "org missing"
        return None
    review.status = "running"
    review.attempts += 1
    review.lease_until = utcnow() + timedelta(seconds=float(timeout) + LEASE_MARGIN_S)
    context, engine = _decision_context(session, org, review)
    return org.memory_bank_id or f"msme:{org.id}", context, engine


def _reflect(memory: MemoryPort, bank: str, level: int, context: str, engine: Any,
             timeout: float) -> tuple[str, dict[str, Any], Optional[str], int]:
    """The slow part (minutes on CPU): runs with no database transaction open."""
    started = time.monotonic()
    try:
        if level == 2:
            q = (f"{context}\n\nAssume this decision failed 60 days from now. List the most likely failure "
                 f"modes, each citing the memory IDs it is based on.")
            r = memory.reflect(bank, q, response_schema=PREMORTEM_SCHEMA, include_facts=True, timeout=timeout)
            texts = [r.text]
            result: dict[str, Any] = {
                "kind": "premortem", "text": r.text, "structured": r.structured,
                "based_on": list(r.based_on_ids), "is_stale": r.is_stale,
            }
        else:
            panel = []
            texts = []
            for key, name, posture in POSTURES:
                q = f"{posture}\n\n{context}\n\nArgue your posture on this decision, citing memory IDs."
                r = memory.reflect(bank, q, response_schema=POSTURE_SCHEMA, include_facts=True, timeout=timeout)
                texts.append(r.text)
                panel.append({"posture": key, "name": name, "text": r.text, "structured": r.structured,
                              "based_on": list(r.based_on_ids), "is_stale": r.is_stale})
            result = {"kind": "regret_panel", "panel": panel, "fault_line": _fault_line(engine),
                      "based_on": sorted({i for p in panel for i in p["based_on"]}),
                      "is_stale": any(p["is_stale"] for p in panel)}
        result["unverified_figures"] = sorted({f for t in texts for f in unverified_figures(t, engine)})
        result["label"] = "From memory (AI-written)"
        status, error = "done", None
    except (MemoryUnavailable, TimeoutError) as exc:
        status, error = "failed", str(exc)[:500]
        result = {"error": "deep review unavailable; the Level 1 result stands"}
    return status, result, error, int((time.monotonic() - started) * 1000)


def _finish(session: Session, review: DeepReview, outcome: tuple[str, dict[str, Any], Optional[str], int]) -> None:
    status, result, error, latency = outcome
    review.status = status
    review.result = jsonable(result)
    review.last_error = error
    review.lease_until = None
    review.latency_ms = latency
    review.model = "hindsight-reflect"
    review.updated_at = utcnow()
    audit(session, review.org_id, "agent", "deep_review.run", "deep_review", review.id,
          f"Level {review.level} deep review {review.status}", {"latency_ms": review.latency_ms})
    session.flush()


def run_deep_review(session: Session, memory: MemoryPort, review: DeepReview, timeout: float = 600.0) -> DeepReview:
    """Execute one review in one session (tests / scripts). Workers use run_review_by_id, which never
    holds a transaction open across reflect. Caller commits."""
    claimed = _claim(session, review, timeout)
    if claimed is None:
        return review
    session.flush()
    bank, context, engine = claimed
    _finish(session, review, _reflect(memory, bank, review.level, context, engine, timeout))
    return review


def run_review_by_id(session_factory: sessionmaker[Session], memory: MemoryPort, review_id: str,
                     timeout: float = 600.0) -> Optional[str]:
    """Claim (short committed tx) -> reflect (no tx open) -> write the result (new short tx).

    On SQLite a transaction held open across a multi-minute reflect would hold the write lock and fail
    every other write with 'database is locked'."""
    with session_factory() as session:
        review = session.get(DeepReview, review_id)
        if review is None or not _claimable(review):
            return None
        claimed = _claim(session, review, timeout)
        session.commit()
        if claimed is None:
            return review.status
        level = review.level
    bank, context, engine = claimed
    outcome = _reflect(memory, bank, level, context, engine, timeout)
    with session_factory() as session:
        review = session.get(DeepReview, review_id)
        if review is None:
            return None
        _finish(session, review, outcome)
        session.commit()
        return review.status


def _claimable(review: DeepReview) -> bool:
    """Queued, or running with an expired lease (the worker died mid-reflect): back to the queue."""
    if review.status == "queued":
        return True
    if review.status == "running" and review.lease_until is not None:
        lease = review.lease_until if review.lease_until.tzinfo else review.lease_until.replace(tzinfo=timezone.utc)
        return lease < datetime.now(timezone.utc)
    return False


def pending_ids(session_factory: sessionmaker[Session], limit: int = 5) -> list[str]:
    """Ids of up to `limit` queued (or lease-expired) reviews, oldest first."""
    with session_factory() as session:
        rows = list(session.scalars(select(DeepReview).where(DeepReview.status.in_(("queued", "running")))
                                    .order_by(DeepReview.created_at)))
        return [r.id for r in rows if _claimable(r)][:limit]


def run_pending(session_factory: sessionmaker[Session], memory: MemoryPort, limit: int = 5,
                timeout: float = 600.0) -> int:
    """Process up to `limit` queued (or lease-expired) reviews, oldest first. Returns the count processed."""
    ids = pending_ids(session_factory, limit)
    for rid in ids:
        run_review_by_id(session_factory, memory, rid, timeout)
    return len(ids)


def release_review(session_factory: sessionmaker[Session], review_id: str) -> bool:
    """Shutdown mid-reflect: hand a still-running review back to the queue now instead of waiting for its
    lease (reflect timeout + margin) to expire. The interrupted attempt is not counted."""
    with session_factory() as session:
        review = session.get(DeepReview, review_id)
        if review is None or review.status != "running":
            return False
        review.status = "queued"
        review.lease_until = None
        review.attempts = max(0, (review.attempts or 0) - 1)
        review.last_error = "worker stopped during reflect; queued for retry"
        session.commit()
        return True


def review_to_dict(row: DeepReview) -> dict[str, Any]:
    return {
        "id": row.id, "decision_id": row.decision_id, "question": row.question, "level": row.level,
        "status": row.status, "result": row.result, "model": row.model, "latency_ms": row.latency_ms,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_reviews(session: Session, org: Org, decision_id: str) -> Iterable[DeepReview]:
    return session.scalars(select(DeepReview).where(DeepReview.org_id == org.id, DeepReview.decision_id == decision_id)
                           .order_by(DeepReview.created_at.desc()))
