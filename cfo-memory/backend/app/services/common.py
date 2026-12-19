"""Cross-cutting service helpers: audit, feed, notifications, memory outbox, business days, config."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Iterable, Optional, Union

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, ConfigValue, FeedItem, MemoryOutbox, Notification, Org, utcnow

OUTBOX_OPS = ("retain", "retain_append", "curate", "kb_ingest", "reprocess")
# Ops that write memory content and therefore must carry role + record_kind tags (§11.3).
TAGGED_OPS = ("retain", "retain_append", "reprocess")
UNCONFIRMED_OUTBOX = ("queued", "leased", "sent", "retry_wait")

CONFIG_DEFAULTS: dict[str, Decimal] = {
    "rbi_bank_rate": Decimal("0.055"),
    "tax.sec115baa.base": Decimal("0.22"),
    "tax.sec115baa.surcharge": Decimal("0.10"),
    "tax.sec115baa.cess": Decimal("0.04"),
    "tax.legacy.base": Decimal("0.30"),
    "tax.legacy.surcharge": Decimal("0"),
    "tax.legacy.cess": Decimal("0.04"),
}


def jsonable(value: Any) -> Any:
    """Recursively convert Decimal -> str, date/datetime -> ISO, tuples/sets -> lists for JSON columns."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in value]
    if hasattr(value, "__dataclass_fields__"):
        return {k: jsonable(getattr(value, k)) for k in value.__dataclass_fields__}
    return value


def audit(
    session: Session,
    org_id: str,
    actor: str,
    action: str,
    target_type: Optional[str],
    target_id: Optional[str],
    summary: str,
    data: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Append an audit_log row in the caller's transaction."""
    row = AuditLog(
        org_id=org_id,
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=summary,
        data=jsonable(data) if data is not None else None,
    )
    session.add(row)
    session.flush()
    return row


def add_feed(
    session: Session,
    org_id: str,
    agent: str,
    title: str,
    body: Optional[str],
    ref_type: Optional[str] = None,
    ref_id: Optional[str] = None,
    occurred_at: Optional[datetime] = None,
) -> FeedItem:
    row = FeedItem(
        org_id=org_id,
        agent=agent,
        title=title,
        body=body,
        ref_type=ref_type,
        ref_id=ref_id,
        occurred_at=occurred_at or utcnow(),
    )
    session.add(row)
    session.flush()
    return row


def notify(
    session: Session,
    org_id: str,
    user_id: Optional[str],
    title: str,
    body: Optional[str],
    ref_type: Optional[str] = None,
    ref_id: Optional[str] = None,
) -> Notification:
    row = Notification(
        org_id=org_id, user_id=user_id, title=title, body=body, ref_type=ref_type, ref_id=ref_id
    )
    session.add(row)
    session.flush()
    return row


def validate_memory_tags(tags: Iterable[str]) -> list[str]:
    """§11.3: >=1 of role:founder/role:ca and >=1 record_kind: tag. Raises ValueError."""
    tag_list = [str(t) for t in tags]
    if not any(t in ("role:founder", "role:ca") for t in tag_list):
        raise ValueError("memory write needs at least one 'role:founder' or 'role:ca' tag")
    if not any(t.startswith("record_kind:") and len(t) > len("record_kind:") for t in tag_list):
        raise ValueError("memory write needs at least one 'record_kind:' tag")
    return tag_list


def _iso_timestamp(ts: Union[str, date, datetime, None]) -> Optional[str]:
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts.isoformat()
    if isinstance(ts, date):
        return datetime(ts.year, ts.month, ts.day, 12, 0, 0).isoformat()
    return str(ts)


def enqueue_memory(
    session: Session,
    org: Org,
    op: str,
    document_id: str,
    content: str,
    context: Optional[str],
    timestamp: Union[str, date, datetime, None],
    tags: Iterable[str],
    metadata: Optional[dict[str, Any]] = None,
) -> MemoryOutbox:
    """Insert a memory_outbox row in the caller's transaction (§11.5).

    op 'retain_append' is sent with update_mode='append'. kb_ingest rows target org.knowledge_bank_id.
    Retain-type ops require role + record_kind tags (ValueError otherwise).
    """
    if op not in OUTBOX_OPS:
        raise ValueError(f"unknown outbox op {op!r}")
    tag_list = list(tags)
    if op in TAGGED_OPS:
        validate_memory_tags(tag_list)
    if op == "kb_ingest":
        bank_id = org.knowledge_bank_id or f"kb:{org.id}"
    else:
        bank_id = org.memory_bank_id or f"msme:{org.id}"
    row = MemoryOutbox(
        org_id=org.id,
        bank_id=bank_id,
        op=op,
        document_id=document_id,
        content=content,
        context=context,
        timestamp=_iso_timestamp(timestamp),
        tags=tag_list,
        meta=jsonable(metadata or {}),
        update_mode="append" if op == "retain_append" else "replace",
        status="queued",
    )
    session.add(row)
    session.flush()
    return row


def outbox_pending(session: Session, org_id: Optional[str] = None) -> int:
    """Count unconfirmed outbox rows (optionally for one org)."""
    stmt = select(func.count()).select_from(MemoryOutbox).where(MemoryOutbox.status.in_(UNCONFIRMED_OUTBOX))
    if org_id is not None:
        stmt = stmt.where(MemoryOutbox.org_id == org_id)
    return int(session.scalar(stmt) or 0)


def memory_status(session: Session, org: Org, memory: Any = None) -> str:
    """'degraded' if memory is down, 'syncing' if the org has unconfirmed outbox rows, else 'ok'."""
    if memory is not None:
        try:
            if not memory.health():
                return "degraded"
        except Exception:
            return "degraded"
    return "syncing" if outbox_pending(session, org.id) else "ok"


def business_day(org: Org, d: date) -> int:
    """Day N relative to org.business_date (Day 0 = today on the demo clock)."""
    return (d - org.business_date).days


def date_for_day(org: Org, n: int) -> date:
    return org.business_date + timedelta(days=int(n))


def load_config(
    session: Session,
    key: str,
    on_date: date,
    org_id: Optional[str] = None,
) -> Union[Decimal, dict[str, Decimal]]:
    """Effective-dated config value as Decimal.

    Org-specific rows win over global (org_id NULL) rows; latest effective_from <= on_date wins.
    A group key like 'tax.sec115baa' returns {'base','surcharge','cess'} Decimals.
    Raises KeyError when neither a row nor a default exists.
    """
    group = {k[len(key) + 1:]: k for k in CONFIG_DEFAULTS if k.startswith(key + ".")}
    if group:
        return {name: load_config(session, full, on_date, org_id) for name, full in group.items()}  # type: ignore[misc]
    stmt = (
        select(ConfigValue)
        .where(ConfigValue.key == key, ConfigValue.effective_from <= on_date)
        .order_by(ConfigValue.effective_from.desc())
    )
    rows = list(session.scalars(stmt))
    chosen = next((r for r in rows if org_id is not None and r.org_id == org_id), None)
    if chosen is None:
        chosen = next((r for r in rows if r.org_id is None), None)
    if chosen is not None:
        return Decimal(str(chosen.value))
    if key in CONFIG_DEFAULTS:
        return CONFIG_DEFAULTS[key]
    raise KeyError(key)
