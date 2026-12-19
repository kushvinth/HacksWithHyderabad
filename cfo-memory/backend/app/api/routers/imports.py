"""Uploads (§16.4): POST /orgs/{id}/imports (multipart kind + file)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.api.errors import AppError
from app.db.models import Member, Org
from app.memory.port import MemoryPort
from app.services import imports as svc
from app.services.common import memory_status

router = APIRouter(tags=["imports"])

KIND_TAG = {"bank_csv": "Bank", "bank_pdf": "Bank", "gstr2b_json": "Invoices", "invoices_csv": "Invoices",
            "bills_csv": "Invoices", "udyam_pdf": "Invoices", "agreement_pdf": "Invoices",
            "loan_letter": "Bank", "audio_opus": "Cash"}


@router.post("/orgs/{org_id}/imports", status_code=201)
def create_import(
    request: Request,
    kind: str = Form(...),
    file: UploadFile = File(...),
    ctx: tuple[Org, Member] = Depends(require_tag("Cash")),
    session: Session = Depends(get_session),
    memory: MemoryPort = Depends(get_memory),
) -> dict[str, Any]:
    from app.api.deps import effective_tags

    org, member = ctx
    tag = KIND_TAG.get(kind)
    if tag is not None and tag not in effective_tags(member):
        raise AppError("forbidden", f"Requires access tag {tag}", status=403, details={"tag": tag})
    # Plain `def`: FastAPI runs this in the threadpool, so the sync DB / blob / Hindsight work below never
    # blocks the event loop (or the asyncio workers) for the length of an upload.
    content = file.file.read()
    settings = request.app.state.settings
    out = svc.import_file(session, org, memory, member.user_id, kind, file.filename or "upload", content,
                          blob_dir=settings.blob_dir, demo_mode=bool(getattr(settings, "demo_mode", True)))
    out["memory_status"] = memory_status(session, org, memory)
    return out
