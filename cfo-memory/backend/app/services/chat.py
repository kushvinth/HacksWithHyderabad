"""Async chat (§17.4): keyword intent rules, recall for 'why' questions, draft decisions for decision questions.

No LLM computes a number here; cash answers come from the engine and narrator templates.
"""

from __future__ import annotations

import importlib
import inspect
import re
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import BankLine, ChatMessage, Encumbrance, Member, Org, utcnow
from app.engine.buffer import buffer_days
from app.engine.money import money_str, q2
from app.memory.port import MemoryPort, MemoryUnavailable
from app.narrator.templates import format_inr
from app.services.common import audit, jsonable

SEBI_KEYWORDS = (
    "stock", "stocks", "share price", "shares", "equity fund", "mutual fund", "mutual funds", "sip ",
    "securities", "nifty", "sensex", "ipo", "crypto", "bitcoin", "f&o", "options trading", "demat",
    "which fund", "invest in", "portfolio",
)
DECISION_KEYWORDS = ("should we", "should i", "can we afford", "take the order", "accept", "rush order",
                     "hire", "buy ", "purchase", "take metro", "take the", "decline")
WHY_KEYWORDS = ("why", "what happened", "history", "last time", "remember", "believe", "what do we know",
                "how did", "lesson")
CASH_KEYWORDS = ("cash", "balance", "runway", "buffer", "floor", "how much money")

REFUSAL_TEXT = ("I can't advise on stocks, mutual funds or other securities. I can help with your cash, "
                "receivables, payables, statutory dues and business decisions.")


# Word-boundary patterns for securities / fund products that the substring list misses (§17.4 SEBI rule).
SEBI_PATTERNS = re.compile(
    r"\b(?:liquid|index|debt|equity|gilt|hybrid|overnight|money[- ]market|arbitrage|elss|flexi[- ]?cap|"
    r"large[- ]?cap|mid[- ]?cap|small[- ]?cap)\s+funds?\b"
    r"|\b(?:etfs?|gold\s+etf|ncds?|debentures?|bonds?|g[- ]?secs?|t[- ]?bills?|treasury\s+bills?|"
    r"reits?|invits?|aifs?|pms|sgbs?|sovereign\s+gold|derivatives?|futures|commodit(?:y|ies)\s+trading)\b"
    r"|\bfunds?\s+(?:or|vs\.?|versus)\b|\b(?:fd|fixed\s+deposit)\s+(?:or|vs\.?|versus)\s+(?:a\s+)?(?:mutual\s+)?fund"
    r"|\bpark\b.*\bfund\b",
    re.IGNORECASE,
)


def is_sebi_refusal(question: str) -> bool:
    q = f" {question.lower()} "
    return any(k in q for k in SEBI_KEYWORDS) or bool(SEBI_PATTERNS.search(question))


def classify(question: str) -> str:
    """'refused' | 'decision' | 'why' | 'cash' | 'general' (first matching rule wins)."""
    q = f" {question.lower().strip()} "
    if is_sebi_refusal(question):
        return "refused"
    if any(k in q for k in WHY_KEYWORDS):
        return "why"
    if any(k in q for k in DECISION_KEYWORDS):
        return "decision"
    if any(k in q for k in CASH_KEYWORDS):
        return "cash"
    return "general"


_AMOUNT_RE = re.compile(r"(?:₹|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(l|lakh|lakhs|cr|crore|k)?\b", re.IGNORECASE)


def parse_amount(question: str) -> Optional[str]:
    """First money-like figure in the question as a 2-dp string (35L -> 3500000.00)."""
    from decimal import Decimal

    for m in _AMOUNT_RE.finditer(question):
        unit = (m.group(2) or "").lower()
        raw = m.group(1).replace(",", "")
        value = Decimal(raw)
        if unit in ("l", "lakh", "lakhs"):
            value *= 100000
        elif unit in ("cr", "crore"):
            value *= 10000000
        elif unit == "k":
            value *= 1000
        elif value < 1000:
            continue
        return money_str(value)
    return None


def create_chat(session: Session, org: Org, member: Member, question: str) -> ChatMessage:
    row = ChatMessage(org_id=org.id, user_id=member.user_id, question=question.strip(), status="queued")
    session.add(row)
    session.flush()
    audit(session, org.id, member.user_id, "chat.ask", "chat", row.id, "Chat question queued",
          {"intent": classify(question)})
    return row


def _lens(member_role: Optional[str]) -> tuple[Optional[list[str]], str]:
    if member_role == "ca":
        return ["role:ca"], "all_strict"
    return None, "any"


def _citations(hits: list[Any]) -> list[dict[str, Any]]:
    return [{"memory_id": h.id, "document_id": h.document_id, "text": h.text, "occurred_start": h.occurred_start,
             "type": h.type} for h in hits]


def _answer_why(session: Session, org: Org, memory: MemoryPort, question: str, role: Optional[str]) -> dict[str, Any]:
    tags, mode = _lens(role)
    try:
        hits = memory.recall(org.memory_bank_id or f"msme:{org.id}", question, tags=tags, tags_match=mode,
                             max_tokens=2048, timeout=2.0)
    except MemoryUnavailable:
        return {"intent": "why", "text": "Past-decision memory is temporarily unavailable.", "citations": [],
                "memory_status": "degraded"}
    hits = hits[:5]
    if not hits:
        text = "I don't have anything in memory about that yet."
    else:
        text = "From memory:\n" + "\n".join(f"- {h.text.splitlines()[0]}" for h in hits)
    return {"intent": "why", "text": text, "citations": _citations(hits), "memory_status": "ok"}


def _answer_cash(session: Session, org: Org) -> dict[str, Any]:
    line = session.scalar(select(BankLine).where(BankLine.org_id == org.id, BankLine.date <= org.business_date)
                          .order_by(BankLine.date.desc(), BankLine.created_at.desc()))
    if line is None or line.balance_after is None:
        return {"intent": "cash", "text": "No reconciled bank balance yet; import a bank statement first.",
                "numbers": {}}
    encs = list(session.scalars(select(Encumbrance).where(Encumbrance.org_id == org.id)))
    if not org.fixed_monthly_outflow or org.fixed_monthly_outflow <= 0:
        return {"intent": "cash", "text": f"Reconciled cash is {format_inr(line.balance_after)}; set your fixed "
                "monthly outflow to see buffer days.", "numbers": {"cash": money_str(line.balance_after)}}
    res = buffer_days(line.balance_after, org.fixed_monthly_outflow,
                      encumbrances=tuple(e.amount for e in encs), floor_days=org.floor_days,
                      sector=org.sector or "manufacturing")
    cash = q2(line.balance_after)
    text = (f"Reconciled cash is {format_inr(cash)} on {line.date.isoformat()}, which is {res.buffer_days} days "
            f"of fixed outflow; your floor is {format_inr(res.floor)}.")
    return {"intent": "cash", "text": text,
            "numbers": {"cash": money_str(cash), "buffer_days": str(res.buffer_days), "floor": money_str(res.floor)}}


def _try_draft_decision(session: Session, org: Org, member: Member, question: str) -> Optional[dict[str, Any]]:
    """Use app.services.decisions if the decisions lane provides a draft-creation function."""
    try:
        mod = importlib.import_module("app.services.decisions")
    except ImportError:
        return None
    fn = next((getattr(mod, n) for n in ("create_draft_from_question", "create_draft", "create_decision")
               if callable(getattr(mod, n, None))), None)
    if fn is None:
        return None
    params = inspect.signature(fn).parameters
    kwargs: dict[str, Any] = {}
    available = {"session": session, "org": org, "member": member, "question": question,
                 "title": question[:200], "category": "credit_order", "actor": member.user_id,
                 "amount": parse_amount(question)}
    for name in params:
        if name in available:
            kwargs[name] = available[name]
    try:
        with session.begin_nested():
            dec = fn(**kwargs)
    except Exception as exc:  # the decisions lane may need more inputs; chat still answers
        return {"error": f"could not open a draft automatically: {type(exc).__name__}"}
    did = getattr(dec, "id", None) or (dec.get("id") if isinstance(dec, dict) else None)
    return {"decision_id": did}


def _answer_decision(session: Session, org: Org, memory: MemoryPort, member: Member, question: str) -> dict[str, Any]:
    draft = _try_draft_decision(session, org, member, question)
    why = _answer_why(session, org, memory, question, member.role)
    amount = parse_amount(question)
    missing = ["thesis", "assumptions", "alternatives", "urgency_context"]
    text = ("Let's set this up as a decision. Before I show options, tell me: why you want it, the numbers you're "
            "assuming (collection day, margin), what else you considered, and how urgent it is.")
    if why["citations"]:
        text += "\n\nRelevant history:\n" + "\n".join(f"- {c['text'].splitlines()[0]}" for c in why["citations"][:3])
    return {"intent": "decision", "text": text, "draft": draft, "amount": amount, "missing_info": missing,
            "citations": why["citations"], "memory_status": why.get("memory_status", "ok")}


NO_ACCESS_TEXT = "You don't have access to {what}. Ask a founder or admin to add the {tag} access tag."


def _has_tag(member: Optional[Member], tag: str) -> bool:
    from app.api.deps import effective_tags

    return member is not None and member.status == "active" and tag in effective_tags(member)


def answer(session: Session, org: Org, memory: MemoryPort, member: Optional[Member], question: str) -> dict[str, Any]:
    intent = classify(question)
    role = member.role if member else None
    if intent == "refused":
        return {"intent": "refused", "text": REFUSAL_TEXT, "citations": []}
    if intent == "cash":
        if not _has_tag(member, "Cash"):
            return {"intent": "cash", "text": NO_ACCESS_TEXT.format(what="cash figures", tag="Cash"),
                    "numbers": {}, "citations": [], "forbidden": True}
        return _answer_cash(session, org)
    # 'why', 'decision' and 'general' all read decision memory: they need the Decisions tag (§18.2).
    if not _has_tag(member, "Decisions"):
        return {"intent": intent if intent != "general" else "why",
                "text": NO_ACCESS_TEXT.format(what="decision memory", tag="Decisions"),
                "citations": [], "forbidden": True}
    if intent == "decision" and member is not None:
        return _answer_decision(session, org, memory, member, question)
    result = _answer_why(session, org, memory, question, role)
    result["intent"] = intent if intent != "decision" else "why"
    return result


def process_chat(session_factory: sessionmaker[Session], memory: MemoryPort, chat_id: str) -> Optional[str]:
    """Answer one queued chat message in its own transaction. Returns the final status."""
    with session_factory() as session:
        row = session.get(ChatMessage, chat_id)
        if row is None or row.status not in ("queued", "running"):
            return None
        org = session.get(Org, row.org_id)
        member = session.scalar(select(Member).where(Member.org_id == row.org_id, Member.user_id == row.user_id))
        row.status = "running"
        session.flush()
        try:
            result = answer(session, org, memory, member, row.question)
            result["answered_at"] = datetime.now().isoformat(timespec="seconds")
            row.answer = jsonable(result)
            row.status = "done"
        except Exception as exc:
            session.rollback()
            row = session.get(ChatMessage, chat_id)
            row.status, row.last_error = "failed", f"{type(exc).__name__}: {exc}"[:500]
        row.updated_at = utcnow()
        session.commit()
        return row.status


def chat_to_dict(row: ChatMessage) -> dict[str, Any]:
    return {"chat_id": row.id, "question": row.question, "status": row.status, "answer": row.answer,
            "error": row.last_error,
            "created_at": row.created_at.isoformat() if row.created_at else None}
