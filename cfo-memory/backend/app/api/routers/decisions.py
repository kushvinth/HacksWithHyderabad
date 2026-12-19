"""Decision routes (spec §10, §19): draft, fill criteria, evaluate, commit approval, journal, review."""

from __future__ import annotations

import csv
import io
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_memory, get_session, require_tag
from app.api.errors import AppError
from app.db.models import Decision, Member, Org
from app.engine.cash import apply_option, project
from app.engine.types import EngineEvent, OptionSpec
from app.engine.money import to_decimal
from app.services import decisions as svc
from app.services import outcomes as outcomes_svc
from app.services.common import memory_status

router = APIRouter(tags=["decisions"])

Ctx = tuple[Org, Member]


class DecisionCreate(BaseModel):
    model_config = ConfigDict(extra="allow")

    category: str
    title: Optional[str] = None
    slug: Optional[str] = None
    counterparty_id: Optional[str] = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    criteria: dict[str, Any] = Field(default_factory=dict)


class DecisionPatch(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: Optional[str] = None
    inputs: Optional[dict[str, Any]] = None
    criteria: Optional[dict[str, Any]] = None


class CommitBody(BaseModel):
    option_id: Optional[str] = None


class ReviewBody(BaseModel):
    kind: str = "manual"


@router.post("/orgs/{org_id}/decisions", status_code=201)
def create_decision(body: DecisionCreate, ctx: Ctx = Depends(require_tag("Decisions")),
                    session: Session = Depends(get_session)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.create_draft(session, org, member, body.model_dump())
    return svc.serialize_decision(session, org, decision)


@router.patch("/orgs/{org_id}/decisions/{decision_id}")
def patch_decision(decision_id: str, body: DecisionPatch, ctx: Ctx = Depends(require_tag("Decisions")),
                   session: Session = Depends(get_session)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.get_decision(session, org, decision_id)
    svc.update_draft(session, org, member, decision, body.model_dump(exclude_none=True))
    return svc.serialize_decision(session, org, decision)


@router.post("/orgs/{org_id}/decisions/{decision_id}/evaluate")
def evaluate_decision(decision_id: str, ctx: Ctx = Depends(require_tag("Decisions")),
                      session: Session = Depends(get_session), memory: Any = Depends(get_memory)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.get_decision(session, org, decision_id)
    return svc.evaluate(session, org, member, decision, memory)


@router.post("/orgs/{org_id}/decisions/{decision_id}/commit", status_code=201)
def commit_decision(decision_id: str, body: CommitBody | None = None, ctx: Ctx = Depends(require_tag("Decisions")),
                    session: Session = Depends(get_session)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.get_decision(session, org, decision_id)
    action = svc.request_commit(session, org, member, decision, body.option_id if body else None)
    return {"action_id": action.id, "kind": action.kind, "status": action.status, "decision_id": decision.id,
            "option_id": action.payload.get("option_id"), "preview": action.preview,
            "approve_via": f"/api/v1/orgs/{org.id}/actions/{action.id}/decide"}


@router.get("/orgs/{org_id}/decisions")
def list_decisions(status: Optional[str] = Query(default=None), ctx: Ctx = Depends(require_tag("Decisions")),
                   session: Session = Depends(get_session), memory: Any = Depends(get_memory)) -> dict[str, Any]:
    org, _ = ctx
    stmt = select(Decision).where(Decision.org_id == org.id).order_by(Decision.created_at.desc())
    if status:
        stmt = stmt.where(Decision.status == status)
    items = [svc.serialize_decision(session, org, d) for d in session.scalars(stmt)]
    return {"items": items, "next_cursor": None, "memory_status": memory_status(session, org, memory)}


@router.get("/orgs/{org_id}/decisions/{decision_id}")
def get_decision(decision_id: str, ctx: Ctx = Depends(require_tag("Decisions")),
                 session: Session = Depends(get_session), memory: Any = Depends(get_memory)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.get_decision(session, org, decision_id)
    body = svc.serialize_decision(session, org, decision, full=True, member=member)
    body["memory_status"] = memory_status(session, org, memory)
    return body


@router.post("/orgs/{org_id}/decisions/{decision_id}/review", status_code=201)
def review_decision(decision_id: str, body: ReviewBody | None = None, ctx: Ctx = Depends(require_tag("Decisions")),
                    session: Session = Depends(get_session), memory: Any = Depends(get_memory)) -> dict[str, Any]:
    org, member = ctx
    decision = svc.get_decision(session, org, decision_id)
    kind = (body.kind if body else "manual") or "manual"
    if kind not in ("d30", "d60", "d90", "manual"):
        raise AppError("invalid_input", "kind must be d30, d60, d90 or manual", status=422)
    outcome = outcomes_svc.run_review(session, org, decision, kind, memory, actor=member.user_id)
    return {**outcomes_svc.outcome_json(outcome), "decision_status": decision.status,
            "memory_status": memory_status(session, org, memory)}


@router.get("/orgs/{org_id}/decisions/{decision_id}/plan.csv")
def plan_csv(decision_id: str, option_id: Optional[str] = Query(default=None), mode: str = Query(default="memory"),
             ctx: Ctx = Depends(require_tag("Decisions")), session: Session = Depends(get_session)) -> Response:
    """Day-by-day closing balance for one option (default: chosen, else recommended)."""
    org, _ = ctx
    decision = svc.get_decision(session, org, decision_id)
    if not decision.evaluation:
        raise AppError("not_evaluated", "Evaluate the decision first", status=409)
    if mode not in ("memory", "books"):
        raise AppError("invalid_input", "mode must be memory or books", status=422)
    opt = svc.find_option(decision, option_id or decision.chosen_option_id
                          or decision.evaluation.get("recommended_option_id") or "")
    inp = svc.projection_input(session, org)
    if decision.status not in svc.FROZEN_STATUSES:
        inp = svc.order_baseline(session, org, decision, inp)  # once committed the option's events are already real
        from datetime import date as _date

        add = tuple(EngineEvent(
            event_id=e["event_id"], label=e["label"], amount=to_decimal(e["amount"]),
            nominal_date=_date.fromisoformat(e["nominal_date"]), category=e["category"], protected=e["protected"],
            discretionary=e["discretionary"], counterparty_id=e["counterparty_id"],
            documents=frozenset(e.get("documents") or ()), invoice_id=e.get("invoice_id"),
        ) for e in opt["events"]["add"])
        inp = apply_option(inp, OptionSpec(opt["engine_option_id"], opt["label"], opt["kind"], add=add,
                                           remove=tuple(opt["events"]["remove"])))
    proj = project(inp, mode)  # type: ignore[arg-type]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["day", "date", "inflow", "outflow", "closing", "under_floor"])
    for p in proj.series:
        writer.writerow([p.day, p.date.isoformat(), str(p.inflow), str(p.outflow), str(p.closing),
                         "yes" if p.closing < proj.floor else "no"])
    filename = f"{decision.id}-{opt['option_id']}-{mode}.csv"
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
