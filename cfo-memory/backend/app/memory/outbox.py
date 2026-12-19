"""Memory outbox processor (§11.5): lease rows, send, confirm, retry with backoff, dead-letter."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import MemoryOutbox, Org, SourceArtifact
from app.memory.port import MemoryPort, RetainItem
from app.memory.templates import expanded_header

LEASE_S = 120
BACKOFF_MIN_S = 5
BACKOFF_MAX_S = 600
MAX_ATTEMPTS = 8
SENDABLE = ("queued", "retry_wait")
RETAIN_OPS = ("retain", "retain_append", "reprocess")


@dataclass
class OutboxStats:
    leased: int = 0
    sent: int = 0
    confirmed: int = 0
    retried: int = 0
    dead: int = 0
    reprocess_enqueued: int = 0
    errors: list[str] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def backoff_seconds(attempts: int) -> int:
    """5 s, 10 s, 20 s ... capped at 10 min (attempts counts failures so far, >= 1)."""
    return int(min(BACKOFF_MAX_S, BACKOFF_MIN_S * (2 ** max(0, attempts - 1))))


def lease_rows(session: Session, now: Optional[datetime] = None, limit: int = 20) -> list[MemoryOutbox]:
    """Lease due rows (queued / retry_wait past next_attempt_at / leased past lease_until)."""
    now = now or _now()
    stmt = (
        select(MemoryOutbox)
        .where(or_(MemoryOutbox.status.in_(SENDABLE), MemoryOutbox.status == "leased"))
        .order_by(MemoryOutbox.created_at)
        .limit(limit * 4)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    rows: list[MemoryOutbox] = []
    # Per-document ordering: while an earlier unsent row for the same (bank, document) is waiting
    # (backoff or another worker's lease), later rows for it stay queued. Otherwise a delayed
    # 'replace' retain could land after - and wipe - the appends written behind it.
    blocked: set[tuple[str, str]] = set()
    for row in session.scalars(stmt):
        key = (row.bank_id or "", row.document_id or "")
        if key in blocked:
            continue
        if row.status == "leased":
            lease = _aware(row.lease_until)
            if lease is not None and lease > now:
                blocked.add(key)
                continue
        elif row.next_attempt_at is not None and _aware(row.next_attempt_at) > now:
            blocked.add(key)
            continue
        row.status = "leased"
        row.lease_until = now + timedelta(seconds=LEASE_S)
        rows.append(row)
        if len(rows) >= limit:
            break
    session.flush()
    return rows


def _fail(session: Session, row: MemoryOutbox, err: str, now: datetime, stats: OutboxStats) -> None:
    row.attempts = (row.attempts or 0) + 1
    row.last_error = err[:2000]
    row.lease_until = None
    if row.attempts >= MAX_ATTEMPTS:
        row.status = "dead"
        stats.dead += 1
        from app.services.common import add_feed

        add_feed(
            session,
            row.org_id,
            "memory",
            "Memory write failed permanently",
            f"Could not save '{row.document_id}' to memory after {row.attempts} attempts. Cash maths is unaffected.",
            ref_type="memory_outbox",
            ref_id=row.id,
        )
    else:
        row.status = "retry_wait"
        row.next_attempt_at = now + timedelta(seconds=backoff_seconds(row.attempts))
        stats.retried += 1


def _kb_bytes(row: MemoryOutbox, meta: dict[str, Any]) -> bytes:
    """The document body: inline content, else the stored upload at meta['blob_path']. Never empty."""
    if row.content:
        return row.content.encode("utf-8")
    blob_path = meta.get("blob_path")
    if blob_path:
        from pathlib import Path

        data = Path(str(blob_path)).read_bytes()  # OSError -> retry / dead-letter, never an empty ingest
        if data:
            return data
    raise ValueError(f"kb_ingest row {row.id} has no content and no readable blob")


def _mark_artifact_indexed(session: Session, artifact_id: Any) -> None:
    """index_retry settled: the upload that was queued while Hindsight was down is now in the KB."""
    if not artifact_id:
        return
    art = session.get(SourceArtifact, str(artifact_id))
    if isinstance(art, SourceArtifact) and art.status == "uploaded":
        art.status = "indexed"


def send_row(session: Session, row: MemoryOutbox, memory: MemoryPort, now: datetime, stats: OutboxStats) -> None:
    """Send one leased row. Retains become 'sent' (awaiting confirm); curate/kb_ingest confirm at once."""
    meta = dict(row.meta or {})
    try:
        if row.op in RETAIN_OPS:
            item = RetainItem(
                content=row.content,
                document_id=row.document_id,
                timestamp=row.timestamp or now.isoformat(),
                context=row.context or "",
                tags=tuple(row.tags or ()),
                metadata={k: str(v) for k, v in meta.items() if not str(k).startswith("_")},
                update_mode="append" if row.update_mode == "append" else "replace",
            )
            result = memory.retain(row.bank_id, [item], async_=True)
            row.operation_id = result.operation_id
            row.status = "sent" if result.operation_id else "confirmed"
            if row.status == "confirmed":
                stats.confirmed += 1
        elif row.op == "curate":
            memory_id = meta.get("memory_id")
            if not memory_id:
                raise ValueError("curate row has no metadata.memory_id")
            memory.curate(
                row.bank_id,
                str(memory_id),
                text=row.content or None,
                state=meta.get("state"),
                reason=meta.get("reason"),
            )
            row.status = "confirmed"
            stats.confirmed += 1
        elif row.op == "kb_ingest":
            memory.kb_ingest(
                row.bank_id, row.document_id, str(meta.get("filename") or f"{row.document_id}.md"),
                _kb_bytes(row, meta), list(row.tags or []),
            )
            row.status = "confirmed"
            stats.confirmed += 1
            _mark_artifact_indexed(session, meta.get("artifact_id"))
        else:
            raise ValueError(f"unknown outbox op {row.op!r}")
    except Exception as exc:  # MemoryUnavailable, KeyError from curate, ValueError ...
        stats.errors.append(f"{row.id}: {exc}")
        if row.op == "curate" and isinstance(exc, (KeyError, LookupError)):
            # The memory does not exist: retrying for ~10 minutes cannot help. Dead-letter at once.
            row.attempts = MAX_ATTEMPTS - 1
        _fail(session, row, f"{exc.__class__.__name__}: {exc}", now, stats)
        return
    row.lease_until = None
    row.last_error = None
    stats.sent += 1


def _unit_count(memory: MemoryPort, row: MemoryOutbox) -> Optional[int]:
    """memory_unit_count from the operation's result metadata when the adapter exposes it."""
    detail_fn: Optional[Callable[..., Any]] = getattr(memory, "operation_detail", None)
    if detail_fn is None or not row.operation_id:
        return None
    try:
        detail = detail_fn(row.bank_id, row.operation_id) or {}
    except Exception:
        return None
    meta = detail.get("result_metadata") or {}
    for key in ("memory_unit_count", "memory_units", "units_created", "facts_extracted"):
        val = meta.get(key)
        if isinstance(val, int):
            return val
        if isinstance(val, list):
            return len(val)
    return None


def confirm_sent(session: Session, memory: MemoryPort, now: Optional[datetime] = None, limit: int = 50) -> OutboxStats:
    """Poll operation status for 'sent' rows; confirm, retry failed, enqueue one reprocess on zero facts."""
    now = now or _now()
    stats = OutboxStats()
    rows = list(session.scalars(select(MemoryOutbox).where(MemoryOutbox.status == "sent").limit(limit)))
    for row in rows:
        try:
            status = memory.operation_status(row.bank_id, row.operation_id or "")
        except Exception as exc:
            stats.errors.append(f"{row.id}: {exc}")
            continue
        if status == "pending":
            continue
        if status == "failed":
            _fail(session, row, f"operation {row.operation_id} failed", now, stats)
            continue
        row.status = "confirmed"
        stats.confirmed += 1
        count = _unit_count(memory, row)
        row.memory_unit_count = count
        if count == 0 and row.op != "reprocess" and not (row.meta or {}).get("_reprocessed"):
            session.add(
                MemoryOutbox(
                    org_id=row.org_id,
                    bank_id=row.bank_id,
                    op="reprocess",
                    document_id=row.document_id,
                    content=expanded_header(row.document_id, row.tags or [], row.context, row.content),
                    context=row.context,
                    timestamp=row.timestamp,
                    tags=list(row.tags or []),
                    meta={**(row.meta or {}), "_reprocessed": "1"},
                    update_mode=row.update_mode,
                    status="queued",
                )
            )
            row.meta = {**(row.meta or {}), "_reprocessed": "1"}
            stats.reprocess_enqueued += 1
    session.flush()
    return stats


def process_once(session_factory: Callable[[], Session], memory: MemoryPort, now: Optional[datetime] = None, limit: int = 20) -> OutboxStats:
    """One worker tick: lease + send, then confirm. Each phase commits its own transaction."""
    now = now or _now()
    stats = OutboxStats()
    with session_factory() as session:
        rows = lease_rows(session, now, limit)
        stats.leased = len(rows)
        session.commit()
        failed_docs: set[tuple[str, str]] = set()
        for row in rows:
            key = (row.bank_id or "", row.document_id or "")
            if key in failed_docs:
                # An earlier row for this document just failed: keep order, release this one for later.
                row.status, row.lease_until = "queued", None
                session.commit()
                continue
            send_row(session, row, memory, now, stats)
            if row.status in ("retry_wait", "dead"):
                failed_docs.add(key)
            session.commit()
    with session_factory() as session:
        confirm = confirm_sent(session, memory, now)
        session.commit()
    stats.confirmed += confirm.confirmed
    stats.retried += confirm.retried
    stats.dead += confirm.dead
    stats.reprocess_enqueued += confirm.reprocess_enqueued
    stats.errors.extend(confirm.errors)
    return stats


def drain(session_factory: Callable[[], Session], memory: MemoryPort, max_ticks: int = 10) -> OutboxStats:
    """Run ticks until nothing is leased or sent (tests and demo seeding)."""
    total = OutboxStats()
    for _ in range(max_ticks):
        s = process_once(session_factory, memory)
        for f in ("leased", "sent", "confirmed", "retried", "dead", "reprocess_enqueued"):
            setattr(total, f, getattr(total, f) + getattr(s, f))
        total.errors.extend(s.errors)
        if s.leased == 0 and s.confirmed == 0:
            break
    return total


__all__ = [
    "OutboxStats", "backoff_seconds", "lease_rows", "send_row", "confirm_sent", "process_once", "drain",
    "MAX_ATTEMPTS", "Org",
]
