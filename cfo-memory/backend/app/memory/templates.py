"""Content builders for every retained memory kind (§11.3, §11.4).

Each builder returns a MemoryDoc (op, document_id, content, context, timestamp, tags, metadata)
that services enqueue with `enqueue_doc(session, org, doc)` in the same transaction as the
business change. Builders take plain values so any lane can call them; numbers are passed in
already computed by the engine and are only formatted here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable, Optional, Sequence, Union

from app.narrator.templates import format_date, format_inr

RECORD_KINDS = ("decision_thesis", "outcome_postmortem", "counterparty_behavior", "statutory_risk", "founder_constraint")
SOURCES = ("bank_reconciled", "gstr2b_reconciled", "founder", "ca", "call")
AGENT_CONTEXT = "The CFO-Memory agent is speaking ({what})"

When = Union[date, datetime, str]


@dataclass(frozen=True)
class MemoryDoc:
    op: str
    document_id: str
    content: str
    context: str
    timestamp: str
    tags: tuple[str, ...]
    metadata: dict[str, Any] = field(default_factory=dict)


# -- ids, tags, timestamps ---------------------------------------------------
def iso_ts(when: When) -> str:
    """Business date/time of the event (never wall clock). Dates map to 12:00 IST-naive."""
    if isinstance(when, datetime):
        return when.isoformat()
    if isinstance(when, date):
        return datetime(when.year, when.month, when.day, 12, 0, 0).isoformat()
    return str(when)


def _ym(when: When) -> tuple[int, int]:
    d = when if isinstance(when, (date, datetime)) else date.fromisoformat(str(when)[:10])
    return d.year, d.month


def cp_document_id(cp_tag: str, when: When) -> str:
    y, m = _ym(when)
    return f"cp-{cp_tag}-{y:04d}-{m:02d}"


def gst_document_id(cp_tag: str, when: When) -> str:
    y, m = _ym(when)
    return f"gst-{y:04d}-{m:02d}-{cp_tag}"


def mse_document_id(cp_tag: str, when: When) -> str:
    y, m = _ym(when)
    return f"mse-{y:04d}-{m:02d}-{cp_tag}"


def correction_document_id(correction_id: str) -> str:
    return f"correction-{correction_id}"


def constraint_document_id(key: str) -> str:
    return f"constraint-{key}"


def build_tags(
    record_kinds: Iterable[str],
    roles: Iterable[str],
    cp_tag: Optional[str] = None,
    source: Optional[str] = None,
    extra: Iterable[str] = (),
) -> tuple[str, ...]:
    """role:* + record_kind:* (+ cp:*, source:*) in a stable order, deduplicated."""
    tags: list[str] = []
    for r in roles:
        if r not in ("founder", "ca"):
            raise ValueError(f"unknown memory role {r!r}")
        tags.append(f"role:{r}")
    for k in record_kinds:
        if k not in RECORD_KINDS:
            raise ValueError(f"unknown record_kind {k!r}")
        tags.append(f"record_kind:{k}")
    if cp_tag:
        tags.append(f"cp:{cp_tag}")
    if source:
        if source not in SOURCES:
            raise ValueError(f"unknown memory source {source!r}")
        tags.append(f"source:{source}")
    tags.extend(extra)
    return tuple(dict.fromkeys(tags))


def founder_context(name: str, about: str) -> str:
    return f"Founder {name} speaking about {about}."


def ca_context(name: str, about: str) -> str:
    return f"CA {name} speaking about {about}."


def agent_context(what: str) -> str:
    return AGENT_CONTEXT.format(what=what)


def _money(x: Any) -> str:
    return format_inr(x) if x is not None and x != "" else "unknown"


# -- builders (§11.4) --------------------------------------------------------
def decision_thesis(
    *,
    decision_id: str,
    title: str,
    category: str,
    committed_on: When,
    founder_name: str,
    thesis: str,
    chosen_option: str,
    assumptions: Sequence[dict[str, Any]] = (),
    alternatives_rejected: Sequence[str] = (),
    projected: Optional[dict[str, Any]] = None,
    urgency_context: Optional[str] = None,
    cp_tag: Optional[str] = None,
) -> MemoryDoc:
    lines = [
        f"DECISION {decision_id}: {title} ({category}), committed on {format_date(_as_date(committed_on))}.",
        f"Chosen option: {chosen_option}.",
        f"Thesis: {thesis}",
    ]
    for a in assumptions:
        lines.append(f"Assumption {a.get('key')}: {a.get('value')} {a.get('unit') or ''} (source: {a.get('source') or 'founder'}).".replace("  ", " "))
    if alternatives_rejected:
        lines.append("Alternatives rejected: " + "; ".join(str(x) for x in alternatives_rejected) + ".")
    if projected:
        lines.append(
            "Engine projection at commit: lowest {low} on Day {day}; floor breach day {breach}.".format(
                low=_money(projected.get("lowest")), day=projected.get("lowest_day", "?"), breach=projected.get("first_breach_day") or "none"
            )
        )
    if urgency_context:
        lines.append(f"Urgency: {urgency_context}")
    return MemoryDoc(
        op="retain",
        document_id=decision_id,
        content="\n".join(lines),
        context=founder_context(founder_name, f"why they committed decision '{title}'"),
        timestamp=iso_ts(committed_on),
        tags=build_tags(["decision_thesis"], ["founder"], cp_tag, "founder"),
        metadata={"decision_id": decision_id, "category": category},
    )


def outcome_postmortem(
    *,
    decision_id: str,
    title: str,
    review_kind: str,
    reviewed_on: When,
    summary: str,
    verdicts: dict[str, str],
    actuals: Optional[dict[str, Any]] = None,
    source: str = "bank_reconciled",
    cp_tag: Optional[str] = None,
) -> MemoryDoc:
    lines = [f"OUTCOME {review_kind} for {decision_id} ({title}), reviewed {format_date(_as_date(reviewed_on))}: {summary}"]
    for key, verdict in verdicts.items():
        actual = (actuals or {}).get(key)
        lines.append(f"Assumption {key}: {verdict}" + (f" (actual: {actual})." if actual is not None else "."))
    return MemoryDoc(
        op="retain_append",
        document_id=decision_id,
        content="\n".join(lines),
        context=agent_context(f"automated {review_kind.lstrip('d')}-day outcome attribution" if review_kind.startswith("d") else "outcome review"),
        timestamp=iso_ts(reviewed_on),
        tags=build_tags(["outcome_postmortem"], ["founder"], cp_tag, source if source in SOURCES else "bank_reconciled"),
        metadata={"decision_id": decision_id, "review_kind": review_kind},
    )


def counterparty_behavior(
    *,
    cp_tag: str,
    cp_name: str,
    on: When,
    statement: str,
    median_delay_days: Any = None,
    p75_delay_days: Any = None,
    condition_document: Optional[str] = None,
    delay_with_document: Any = None,
    delay_without_document: Any = None,
    drift: Optional[dict[str, Any]] = None,
    sample_invoice_ids: Sequence[str] = (),
    statutory: bool = False,
    profile_version: Optional[int] = None,
) -> MemoryDoc:
    lines = [f"PAYMENT BEHAVIOUR of {cp_name} as of {format_date(_as_date(on))}: {statement}"]
    if condition_document:
        lines.append(
            f"Pays about {delay_with_document} days late when the {condition_document} is attached, "
            f"about {delay_without_document} days late without it."
        )
    elif median_delay_days is not None:
        lines.append(f"Typical delay {median_delay_days} days after due date (75th percentile {p75_delay_days}).")
    if drift and drift.get("kind"):
        lines.append(f"Behaviour {drift['kind']}: moved from {drift.get('old_median')} to {drift.get('new_median')} days.")
    if sample_invoice_ids:
        lines.append("Based on reconciled invoices: " + ", ".join(sample_invoice_ids) + ".")
    roles = ["founder", "ca"] if statutory else ["founder"]
    return MemoryDoc(
        op="retain_append",
        document_id=cp_document_id(cp_tag, on),
        content="\n".join(lines),
        context=agent_context(f"payment profile update for {cp_name} from bank-reconciled payments"),
        timestamp=iso_ts(on),
        tags=build_tags(["counterparty_behavior"], roles, cp_tag, "bank_reconciled"),
        metadata={"cp_tag": cp_tag, "profile_version": profile_version or ""},
    )


def gst_default(
    *, cp_tag: str, cp_name: str, on: When, blocked_itc: Any, reason: str, holdback: str = "recommended"
) -> MemoryDoc:
    content = (
        f"GST RISK with supplier {cp_name} on {format_date(_as_date(on))}: {reason}. "
        f"Input tax credit of {_money(blocked_itc)} is blocked. Holdback status: {holdback}."
    )
    return MemoryDoc(
        op="retain",
        document_id=gst_document_id(cp_tag, on),
        content=content,
        context=agent_context(f"GSTR-2B reconciliation for {cp_name}"),
        timestamp=iso_ts(on),
        tags=build_tags(["counterparty_behavior", "statutory_risk"], ["founder", "ca"], cp_tag, "gstr2b_reconciled"),
        metadata={"cp_tag": cp_tag, "holdback": holdback},
    )


def mse_due_risk(
    *, cp_tag: str, cp_name: str, on: When, amount: Any, due_date: date, status: str, tax_hit: Any = None
) -> MemoryDoc:
    content = (
        f"MSME DUE {status.upper()}: {_money(amount)} owed to {cp_name} (micro/small enterprise) "
        f"is statutorily due by {format_date(due_date)}."
    )
    if tax_hit is not None:
        content += f" If unpaid by then, {_money(tax_hit)} of tax becomes payable for the year under Sec 43B(h)."
    return MemoryDoc(
        op="retain",
        document_id=mse_document_id(cp_tag, on),
        content=content,
        context=agent_context(f"MSME payables check for {cp_name}"),
        timestamp=iso_ts(on),
        tags=build_tags(["statutory_risk"], ["ca", "founder"], cp_tag, "bank_reconciled"),
        metadata={"cp_tag": cp_tag, "status": status},
    )


def call_result(
    *,
    cp_tag: str,
    cp_name: str,
    on: When,
    founder_name: str,
    outcome: str,
    promised_date: Optional[date] = None,
    rule: Optional[str] = None,
    dispute: Optional[str] = None,
    invoice_ref: Optional[str] = None,
) -> MemoryDoc:
    parts = [f"CALL RESULT with {cp_name} on {format_date(_as_date(on))}: {outcome}."]
    if invoice_ref:
        parts.append(f"Invoice {invoice_ref}.")
    if promised_date:
        parts.append(f"They promised payment by {format_date(promised_date)}.")
    if rule:
        parts.append(f"Stated rule: {rule}.")
    if dispute:
        parts.append(f"Dispute raised: {dispute}.")
    return MemoryDoc(
        op="retain_append",
        document_id=cp_document_id(cp_tag, on),
        content=" ".join(parts),
        context=founder_context(founder_name, f"a collection call with {cp_name}"),
        timestamp=iso_ts(on),
        tags=build_tags(["counterparty_behavior"], ["founder"], cp_tag, "call"),
        metadata={"cp_tag": cp_tag, "kind": "call_result"},
    )


def correction(
    *,
    correction_id: str,
    on: When,
    by_role: str,
    by_name: str,
    subject: str,
    old: str,
    new: str,
    reason: str,
    record_kinds: Sequence[str] = ("counterparty_behavior",),
    cp_tag: Optional[str] = None,
) -> MemoryDoc:
    role = "ca" if by_role == "ca" else "founder"
    speaker = ca_context(by_name, subject) if role == "ca" else founder_context(by_name, subject)
    content = (
        f"CORRECTION on {format_date(_as_date(on))} about {subject}: previously believed '{old}'. "
        f"Now: '{new}'. Reason: {reason}."
    )
    return MemoryDoc(
        op="retain",
        document_id=correction_document_id(correction_id),
        content=content,
        context=speaker,
        timestamp=iso_ts(on),
        tags=build_tags(record_kinds, [role], cp_tag, role),
        metadata={"correction_id": correction_id},
    )


def founder_constraint(*, key: str, on: When, founder_name: str, statement: str) -> MemoryDoc:
    return MemoryDoc(
        op="retain",
        document_id=constraint_document_id(key),
        content=f"FOUNDER POLICY ({key}) set on {format_date(_as_date(on))}: {statement}",
        context=founder_context(founder_name, "their cash policy and risk tolerance"),
        timestamp=iso_ts(on),
        tags=build_tags(["founder_constraint"], ["founder"], None, "founder"),
        metadata={"key": key},
    )


def expanded_header(row_document_id: str, tags: Sequence[str], context: Optional[str], content: str) -> str:
    """Structured header prepended on a zero-fact reprocess (§11.5 step 3)."""
    kinds = [t.split(":", 1)[1] for t in tags if t.startswith("record_kind:")]
    cps = [t.split(":", 1)[1] for t in tags if t.startswith("cp:")]
    header = [
        "RECORD TYPE: " + (", ".join(kinds) or "unknown"),
        "DOCUMENT: " + row_document_id,
        "COUNTERPARTY: " + (", ".join(cps) or "n/a"),
        "SPEAKER: " + (context or "unknown"),
        "FACTS TO EXTRACT: who, what was decided or observed, when (business date), conditions, and outcome.",
        "---",
    ]
    return "\n".join(header) + "\n" + content


def enqueue_doc(session: Any, org: Any, doc: MemoryDoc) -> Any:
    """Insert the doc into memory_outbox (validates tags). Returns the MemoryOutbox row."""
    from app.services.common import enqueue_memory

    return enqueue_memory(
        session, org, doc.op, doc.document_id, doc.content, doc.context, doc.timestamp, doc.tags, doc.metadata
    )


def _as_date(when: When) -> date:
    if isinstance(when, datetime):
        return when.date()
    if isinstance(when, date):
        return when
    return date.fromisoformat(str(when)[:10])
