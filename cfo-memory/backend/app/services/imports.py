"""Imports (§16.4): bank CSV, invoices/bills CSV, GSTR-2B JSON and PDFs (to the KB).

Validation rejects rows (reported per row) rather than whole files: ISO dates, Decimal with at most
2 decimal places, subtotal + tax = total, due >= issue, no duplicate numbers, bank balance continuity.
Re-importing the same file (same SHA-256) is a no-op. Raw rows are never retained into memory.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import BankLine, CashEvent, Consent, Counterparty, Invoice, Org, SourceArtifact, new_id, slugify
from app.engine.money import q2
from app.memory.port import MemoryUnavailable
from app.services.common import add_feed, audit, enqueue_memory

CSV_KINDS = ("bank_csv", "invoices_csv", "bills_csv")
KB_KINDS = ("udyam_pdf", "agreement_pdf", "bank_pdf", "loan_letter")
BLOB_ONLY_KINDS = ("audio_opus",)
KINDS = CSV_KINDS + ("gstr2b_json",) + KB_KINDS + BLOB_ONLY_KINDS
MAX_BYTES = 10 * 1024 * 1024


class RowError(ValueError):
    def __init__(self, field: str, code: str, message: str) -> None:
        super().__init__(message)
        self.field, self.code, self.message = field, code, message


def _date(row: dict[str, str], field: str, required: bool = True) -> Optional[date]:
    raw = (row.get(field) or "").strip()
    if not raw:
        if required:
            raise RowError(field, "required", f"{field} is required")
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise RowError(field, "invalid_date", f"{field} must be an ISO date (YYYY-MM-DD)") from exc


def _amount(row: dict[str, str], field: str, required: bool = True) -> Optional[Decimal]:
    raw = (row.get(field) or "").strip().replace(",", "")
    if not raw:
        if required:
            raise RowError(field, "required", f"{field} is required")
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise RowError(field, "invalid_amount", f"{field} must be a decimal amount") from exc
    if not value.is_finite():
        raise RowError(field, "invalid_amount", f"{field} must be a decimal amount")
    if -value.as_tuple().exponent > 2:  # type: ignore[operator]
        raise RowError(field, "too_many_decimals", f"{field} has more than 2 decimal places")
    return q2(value)


def _err(row_no: int, e: RowError) -> dict[str, Any]:
    return {"row": row_no, "field": e.field, "code": e.code, "message": e.message}


def _read_csv(content: bytes) -> list[dict[str, str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("invalid_file", "CSV must be UTF-8", status=422) from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AppError("invalid_file", "CSV has no header row", status=422)
    return [{(k or "").strip().lower(): (v or "") for k, v in r.items()} for r in reader]


def _has_active_consent(session: Session, org_id: str) -> Optional[bool]:
    """True if an active financial_data consent exists, False if only withdrawn ones, None if none at all."""
    rows = session.scalars(
        select(Consent).where(Consent.org_id == org_id, Consent.purpose == "financial_data")
    ).all()
    if not rows:
        return None
    return any(r.withdrawn_at is None for r in rows)


def _blob_path(blob_dir: str, org_id: str, sha: str, filename: str) -> Path:
    suffix = Path(filename or "").suffix.lower()[:10]
    return Path(blob_dir) / org_id / sha[:2] / f"{sha}{suffix}"


# ------------------------------------------------------------------ bank CSV

def import_bank_csv(session: Session, org: Org, artifact: SourceArtifact, content: bytes) -> dict[str, Any]:
    """Columns: date, description, amount (signed), balance (optional), external_id (optional)."""
    rows = _read_csv(content)
    errors: list[dict[str, Any]] = []
    imported = skipped = 0
    prev_balance: Optional[Decimal] = None
    seen: set[str] = set()
    for i, row in enumerate(rows, start=2):
        try:
            d = _date(row, "date")
            amount = _amount(row, "amount")
            balance = _amount(row, "balance", required=False)
            if balance is None:
                balance = _amount(row, "balance_after", required=False)
            desc = (row.get("description") or row.get("narration") or "").strip()
            if not desc:
                raise RowError("description", "required", "description is required")
            if prev_balance is not None and balance is not None and q2(prev_balance + amount) != balance:
                raise RowError("balance", "balance_discontinuity",
                               f"balance {balance} != previous {prev_balance} + amount {amount}")
        except RowError as e:
            errors.append(_err(i, e))
            prev_balance = None  # continuity restarts after a rejected row
            continue
        if balance is not None:
            prev_balance = balance
        ext = (row.get("external_id") or row.get("ref") or "").strip() or hashlib.sha256(
            f"{d}|{desc}|{amount}|{balance}".encode()).hexdigest()[:24]
        if ext in seen or session.scalar(
            select(BankLine.id).where(BankLine.org_id == org.id, BankLine.external_id == ext)
        ):
            skipped += 1
            continue
        seen.add(ext)
        session.add(BankLine(org_id=org.id, date=d, description=desc, amount=amount, balance_after=balance,
                             external_id=ext, source_artifact_id=artifact.id))
        imported += 1
    session.flush()
    return {"rows": len(rows), "imported": imported, "duplicates_skipped": skipped, "rejected": len(errors),
            "errors": errors}


# ------------------------------------------------------------------ invoices / bills CSV

def _counterparty(session: Session, org: Org, name: str, kind: str, gstin: Optional[str]) -> Counterparty:
    cp = session.scalar(select(Counterparty).where(Counterparty.org_id == org.id, Counterparty.name == name))
    if cp is None:
        cp = Counterparty(id=new_id("cp"), org_id=org.id, name=name, tag=slugify(name) or new_id("cp"),
                          kind=kind, gstin=gstin or None)
        session.add(cp)
        session.flush()
    elif gstin and not cp.gstin:
        cp.gstin = gstin
    return cp


def import_invoices_csv(
    session: Session, org: Org, artifact: SourceArtifact, content: bytes, default_direction: str,
) -> dict[str, Any]:
    """Columns: number, counterparty, issue_date, due_date, subtotal, tax, total, direction (AR/AP), gstin."""
    rows = _read_csv(content)
    errors: list[dict[str, Any]] = []
    imported = 0
    counts: dict[str, int] = {}
    for row in rows:
        key = ((row.get("direction") or default_direction).strip().upper(), (row.get("number") or "").strip())
        counts[key[0] + "|" + key[1]] = counts.get(key[0] + "|" + key[1], 0) + 1
    for i, row in enumerate(rows, start=2):
        try:
            number = (row.get("number") or row.get("invoice_number") or "").strip()
            if not number:
                raise RowError("number", "required", "number is required")
            direction = (row.get("direction") or default_direction).strip().upper()
            if direction not in ("AR", "AP"):
                raise RowError("direction", "invalid_direction", "direction must be AR or AP")
            name = (row.get("counterparty") or row.get("customer") or row.get("supplier") or "").strip()
            if not name:
                raise RowError("counterparty", "required", "counterparty is required")
            issue = _date(row, "issue_date")
            due = _date(row, "due_date")
            subtotal = _amount(row, "subtotal")
            tax = _amount(row, "tax")
            total = _amount(row, "total")
            if q2(subtotal + tax) != total:
                raise RowError("total", "total_mismatch", f"subtotal {subtotal} + tax {tax} != total {total}")
            if due < issue:
                raise RowError("due_date", "due_before_issue", "due_date is before issue_date")
            if counts.get(direction + "|" + number, 0) > 1:
                raise RowError("number", "duplicate_number", f"number {number} appears more than once in file")
            if session.scalar(select(Invoice.id).where(
                Invoice.org_id == org.id, Invoice.direction == direction, Invoice.number == number
            )):
                raise RowError("number", "duplicate_number", f"number {number} already exists")
        except RowError as e:
            errors.append(_err(i, e))
            continue
        cp = _counterparty(session, org, name, "customer" if direction == "AR" else "supplier",
                           (row.get("gstin") or "").strip() or None)
        inv = Invoice(id=new_id("inv"), org_id=org.id, number=number, direction=direction, counterparty_id=cp.id,
                      issue_date=issue, acceptance_date=issue if direction == "AP" else None, due_date=due,
                      subtotal=subtotal, tax=tax, total=total)
        session.add(inv)
        session.flush()
        session.add(CashEvent(
            org_id=org.id, label=f"{'Invoice' if direction == 'AR' else 'Bill'} {number} · {name}",
            amount=total if direction == "AR" else -total, nominal_date=due,
            category="receivable" if direction == "AR" else "payable", counterparty_id=cp.id,
            invoice_id=inv.id, status="expected", origin="import", origin_ref=artifact.id,
        ))
        imported += 1
    session.flush()
    return {"rows": len(rows), "imported": imported, "rejected": len(errors), "errors": errors}


# ------------------------------------------------------------------ GSTR-2B JSON

def import_gstr2b(session: Session, org: Org, artifact: SourceArtifact, content: bytes) -> dict[str, Any]:
    """Match GSTR-2B B2B lines (docdata.b2b[].inv[].inum) to AP invoices and mark gstr2b_status."""
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AppError("invalid_file", "GSTR-2B must be valid UTF-8 JSON", status=422) from exc
    root = data.get("data", data) if isinstance(data, dict) else {}
    b2b = (root.get("docdata") or {}).get("b2b") or root.get("b2b") or []
    matched: list[str] = []
    unmatched: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for s_idx, supplier in enumerate(b2b):
        gstin = supplier.get("ctin")
        for inv in supplier.get("inv") or []:
            number = str(inv.get("inum") or "").strip()
            if not number:
                errors.append({"row": s_idx, "field": "inum", "code": "required", "message": "inum missing"})
                continue
            row = session.scalar(select(Invoice).where(
                Invoice.org_id == org.id, Invoice.direction == "AP", Invoice.number == number
            ))
            if row is None:
                unmatched.append({"number": number, "gstin": gstin})
                continue
            row.gstr2b_status = "matched"
            matched.append(number)
    session.flush()
    missing = _mark_missing_from_2b(session, org, root, b2b, set(matched))
    return {"rows": len(matched) + len(unmatched) + len(errors), "imported": len(matched), "matched": matched,
            "unmatched_in_2b": unmatched, "missing_from_2b": missing, "rejected": len(errors), "errors": errors}


def _2b_periods(session: Session, org: Org, root: dict[str, Any], b2b: list[Any], matched: set[str]) -> set[tuple[int, int]]:
    """Return periods (year, month) the 2B covers: rtnprd 'MMYYYY', else the matched / listed invoice dates."""
    rtnprd = str(root.get("rtnprd") or "").strip()
    if len(rtnprd) == 6 and rtnprd.isdigit():
        return {(int(rtnprd[2:]), int(rtnprd[:2]))}
    periods: set[tuple[int, int]] = set()
    if matched:
        for inv in session.scalars(select(Invoice).where(Invoice.org_id == org.id, Invoice.direction == "AP",
                                                         Invoice.number.in_(matched))):
            periods.add((inv.issue_date.year, inv.issue_date.month))
    for supplier in b2b:
        for inv in supplier.get("inv") or []:
            dt = str(inv.get("dt") or "")
            try:
                d, m, y = (int(x) for x in dt.split("-"))
                periods.add((y, m))
            except ValueError:
                continue
    return periods


def _mark_missing_from_2b(session: Session, org: Org, root: dict[str, Any], b2b: list[Any],
                          matched: set[str]) -> list[str]:
    """§8.4 Sec 16(2)(aa): AP invoices of the 2B's period(s) from GST-registered suppliers that the 2B does
    not list are 'missing' (their ITC is blocked); those suppliers get gst_holdback='recommended'."""
    periods = _2b_periods(session, org, root, b2b, matched)
    if not periods:
        return []
    missing: list[str] = []
    rows = session.scalars(select(Invoice).where(
        Invoice.org_id == org.id, Invoice.direction == "AP", Invoice.gstr2b_status.in_(("n_a", "missing"))))
    for inv in rows:
        if inv.number in matched or (inv.issue_date.year, inv.issue_date.month) not in periods:
            continue
        itc = inv.itc_claimed if inv.itc_claimed and inv.itc_claimed > 0 else (inv.tax or 0)
        if not itc or itc <= 0:
            continue
        cp = session.get(Counterparty, inv.counterparty_id)
        if cp is None or not cp.gstin:
            continue  # unregistered supplier: nothing expected in 2B
        inv.gstr2b_status = "missing"
        if cp.gst_holdback in (None, "", "none"):
            cp.gst_holdback = "recommended"
        missing.append(inv.number)
    session.flush()
    return missing


# ------------------------------------------------------------------ entry point

def import_file(
    session: Session,
    org: Org,
    memory: Any,
    actor_id: str,
    kind: str,
    filename: str,
    content: bytes,
    blob_dir: str,
    demo_mode: bool = True,
) -> dict[str, Any]:
    """Store the file by SHA-256, validate/import by kind, KB-ingest documents. Same SHA-256 -> no-op."""
    if kind not in KINDS:
        raise AppError("validation_error", f"kind must be one of {KINDS}", status=422, details={"kind": kind})
    if not content:
        raise AppError("invalid_file", "file is empty", status=422)
    if len(content) > MAX_BYTES:
        raise AppError("file_too_large", "file exceeds 10 MB", status=413)
    consent = _has_active_consent(session, org.id)
    if consent is False or (consent is None and not demo_mode):
        raise AppError("consent_required", "Record financial_data consent before importing", status=403,
                       details={"purpose": "financial_data"})
    sha = hashlib.sha256(content).hexdigest()
    existing = session.scalar(
        select(SourceArtifact).where(SourceArtifact.org_id == org.id, SourceArtifact.sha256 == sha)
    )
    if existing is not None:
        return {"artifact": artifact_view(existing), "duplicate": True, "result": None,
                "message": "Same file already imported; nothing changed"}

    path = _blob_path(blob_dir, org.id, sha, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    artifact = SourceArtifact(id=new_id("art"), org_id=org.id, sha256=sha, kind=kind, filename=filename,
                              blob_path=str(path), size_bytes=len(content), channel_mode="live",
                              status="uploaded", uploaded_by=actor_id)
    session.add(artifact)
    session.flush()

    result: dict[str, Any]
    if kind == "bank_csv":
        result = import_bank_csv(session, org, artifact, content)
    elif kind in ("invoices_csv", "bills_csv"):
        result = import_invoices_csv(session, org, artifact, content, "AR" if kind == "invoices_csv" else "AP")
    elif kind == "gstr2b_json":
        result = import_gstr2b(session, org, artifact, content)
    elif kind in KB_KINDS:
        doc_id = f"artifact-{sha[:16]}"
        tags = [f"kind:{kind}"]
        try:
            artifact.kb_document_id = memory.kb_ingest(
                org.knowledge_bank_id or f"kb:{org.id}", doc_id, filename, content, tags
            )
            artifact.status = "indexed"
            result = {"kb_document_id": artifact.kb_document_id, "memory": "ok"}
        except MemoryUnavailable:
            enqueue_memory(session, org, "kb_ingest", doc_id, "", f"upload {kind}", None, tags,
                           {"blob_path": str(path), "filename": filename, "artifact_id": artifact.id})
            # §16.4: the file stays in the blob store; the outbox worker re-reads it from blob_path
            # (index_retry) and flips the artifact to 'indexed' once Hindsight takes it.
            artifact.kb_document_id = doc_id
            result = {"kb_document_id": doc_id, "memory": "degraded", "queued": True, "index_retry": True}
    else:
        result = {"stored": True, "note": "voice-note transcription is not implemented in this build"}

    if kind in CSV_KINDS or kind == "gstr2b_json":
        artifact.errors = result.get("errors", [])
        artifact.status = "rejected" if result.get("imported", 0) == 0 and result.get("rejected") else "validated"
    session.flush()
    add_feed(session, org.id, "connectors", f"Imported {filename}",
             f"{kind}: {result.get('imported', 0)} imported, {result.get('rejected', 0)} rejected",
             "source_artifact", artifact.id)
    audit(session, org.id, actor_id, "import.create", "source_artifact", artifact.id,
          f"Imported {kind} ({len(content)} bytes)",
          {"sha256": sha, "kind": kind, "imported": result.get("imported"), "rejected": result.get("rejected")})
    return {"artifact": artifact_view(artifact), "duplicate": False, "result": result}


def artifact_view(a: SourceArtifact) -> dict[str, Any]:
    return {"id": a.id, "kind": a.kind, "filename": a.filename, "sha256": a.sha256, "status": a.status,
            "size_bytes": a.size_bytes, "kb_document_id": a.kb_document_id, "errors": a.errors or []}
