"""Deterministic in-memory MemoryPort for tests and HINDSIGHT_ENABLED=false."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.memory.port import (
    KBHit,
    MemoryHit,
    MemoryUnavailable,
    MentalModel,
    OperationStatus,
    ReflectResult,
    RetainItem,
    RetainResult,
    TagsMatch,
    knowledge_bank_id,
    memory_bank_id,
)

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "is", "it", "by", "at", "with", "what", "how"}


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def tags_match_ok(item_tags: tuple[str, ...], tags: Optional[list[str]], mode: str) -> bool:
    """Hindsight tags_match semantics. Non-strict modes include untagged memories."""
    if not tags:
        return True
    wanted = set(tags)
    have = set(item_tags)
    if not have:
        return mode in ("any", "all")
    if mode in ("any", "any_strict"):
        return bool(have & wanted)
    if mode in ("all", "all_strict"):
        return wanted <= have
    raise ValueError(f"unknown tags_match {mode!r}")


@dataclass
class _Unit:
    id: str
    document_id: str
    text: str
    timestamp: str
    context: str
    tags: tuple[str, ...]
    metadata: dict[str, Any]
    type: str = "world"
    state: str = "active"
    seq: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _KBDoc:
    document_id: str
    filename: str
    text: str
    tags: tuple[str, ...]


@dataclass
class _Bank:
    name: str
    units: dict[str, _Unit] = field(default_factory=dict)  # by document_id
    kb_docs: dict[str, _KBDoc] = field(default_factory=dict)
    mental_models: dict[str, MentalModel] = field(default_factory=dict)


class FakeMemory:
    """Implements MemoryPort entirely in memory. Set `unavailable = True` to simulate an outage."""

    def __init__(self) -> None:
        self.banks: dict[str, _Bank] = {}
        self.operations: dict[str, OperationStatus] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.unavailable = False
        self._op_seq = 0
        self._unit_seq = 0

    # -- helpers ---------------------------------------------------------
    def _record(self, method: str, **kwargs: Any) -> None:
        self.calls.append((method, kwargs))
        if self.unavailable:
            raise MemoryUnavailable(f"FakeMemory unavailable ({method})")

    def _bank(self, bank_id: str, create: bool = False) -> Optional[_Bank]:
        bank = self.banks.get(bank_id)
        if bank is None and create:
            bank = self.banks[bank_id] = _Bank(name=bank_id)
        return bank

    @staticmethod
    def _unit_id(bank_id: str, document_id: str) -> str:
        return "fm_" + hashlib.sha1(f"{bank_id}|{document_id}".encode()).hexdigest()[:12]

    def calls_of(self, method: str) -> list[dict[str, Any]]:
        return [kw for name, kw in self.calls if name == method]

    def set_mental_model(self, bank_id: str, model: MentalModel) -> None:
        self._bank(bank_id, create=True).mental_models[model.id] = model  # type: ignore[union-attr]

    # -- MemoryPort ------------------------------------------------------
    def ensure_banks(self, org_id: str, name: str) -> tuple[str, str]:
        self._record("ensure_banks", org_id=org_id, name=name)
        mb, kb = memory_bank_id(org_id), knowledge_bank_id(org_id)
        self._bank(mb, create=True)
        self._bank(kb, create=True)
        return mb, kb

    def retain(self, bank_id: str, items: list[RetainItem], async_: bool = True) -> RetainResult:
        self._record("retain", bank_id=bank_id, items=list(items), async_=async_)
        bank = self._bank(bank_id, create=True)
        assert bank is not None
        for item in items:
            existing = bank.units.get(item.document_id)
            self._unit_seq += 1
            if existing is not None and item.update_mode == "append":
                existing.text = f"{existing.text}\n{item.content}"
                existing.tags = tuple(dict.fromkeys(existing.tags + tuple(item.tags)))
                existing.metadata = {**existing.metadata, **item.metadata}
                existing.timestamp = item.timestamp or existing.timestamp
                existing.seq = self._unit_seq
                existing.history.append({"event": "append", "text": item.content})
            else:
                unit = _Unit(
                    id=self._unit_id(bank_id, item.document_id),
                    document_id=item.document_id,
                    text=item.content,
                    timestamp=item.timestamp,
                    context=item.context,
                    tags=tuple(item.tags),
                    metadata=dict(item.metadata),
                    type=str(item.metadata.get("type", "world")),
                    seq=self._unit_seq,
                )
                unit.history.append({"event": "retain", "text": item.content})
                bank.units[item.document_id] = unit
        self._op_seq += 1
        op_id = f"op-{self._op_seq}"
        self.operations[op_id] = "completed"
        return RetainResult(operation_id=op_id)

    def recall(
        self,
        bank_id: str,
        query: str,
        tags: Optional[list[str]] = None,
        tags_match: TagsMatch = "any",
        types: Optional[list[str]] = None,
        max_tokens: int = 2048,
        timeout: float = 2.0,
    ) -> list[MemoryHit]:
        self._record("recall", bank_id=bank_id, query=query, tags=tags, tags_match=tags_match, types=types)
        bank = self._bank(bank_id)
        if bank is None:
            return []
        q = _tokens(query)
        scored: list[tuple[int, int, _Unit]] = []
        for unit in bank.units.values():
            if unit.state == "invalidated":
                continue
            if types and unit.type not in types:
                continue
            if not tags_match_ok(unit.tags, tags, tags_match):
                continue
            score = len(q & _tokens(unit.text)) if q else 1
            if score > 0:
                scored.append((score, unit.seq, unit))
        scored.sort(key=lambda t: (-t[0], -t[1]))
        hits: list[MemoryHit] = []
        budget = max_tokens
        for _, _, unit in scored:
            cost = max(1, len(unit.text.split()))
            if hits and cost > budget:
                break
            budget -= cost
            hits.append(
                MemoryHit(
                    id=unit.id,
                    text=unit.text,
                    type=unit.type,
                    tags=unit.tags,
                    occurred_start=unit.timestamp,
                    document_id=unit.document_id,
                    proof_count=max(1, len(unit.history)),
                    metadata=dict(unit.metadata),
                )
            )
        return hits

    def reflect(
        self,
        bank_id: str,
        query: str,
        response_schema: Optional[dict[str, Any]] = None,
        include_facts: bool = True,
        timeout: float = 600.0,
    ) -> ReflectResult:
        self._record("reflect", bank_id=bank_id, query=query, response_schema=response_schema)
        hits = self.recall(bank_id, query, max_tokens=10_000)[:5]
        self.calls.pop()  # internal recall is not a caller-visible call
        if hits:
            lines = [f"[{h.id}] {h.text}" for h in hits]
            text = f"Based on {len(hits)} memories:\n" + "\n".join(lines)
        else:
            text = "No relevant memories found."
        ids = tuple(h.id for h in hits)
        structured = {"answer": text, "based_on": list(ids)} if response_schema is not None else None
        return ReflectResult(text=text, based_on_ids=ids, structured=structured, is_stale=False)

    def kb_ingest(
        self, kb_id: str, document_id: str, filename: str, content: bytes, tags: Optional[list[str]] = None
    ) -> str:
        self._record("kb_ingest", kb_id=kb_id, document_id=document_id, filename=filename, tags=tags)
        try:
            text = content.decode("utf-8")
        except (UnicodeDecodeError, AttributeError):
            text = content if isinstance(content, str) else ""
        bank = self._bank(kb_id, create=True)
        assert bank is not None
        bank.kb_docs[document_id] = _KBDoc(document_id, filename, text, tuple(tags or ()))
        return document_id

    def kb_search(self, kb_id: str, query: str, timeout: float = 2.0) -> list[KBHit]:
        self._record("kb_search", kb_id=kb_id, query=query)
        bank = self._bank(kb_id)
        if bank is None:
            return []
        q = _tokens(query)
        if not q:
            return []
        hits: list[KBHit] = []
        for doc in bank.kb_docs.values():
            overlap = len(q & _tokens(doc.text + " " + doc.filename))
            if overlap:
                hits.append(KBHit(doc.document_id, doc.filename, doc.text[:500], overlap / len(q)))
        hits.sort(key=lambda h: (-h.score, h.document_id))
        return hits

    def curate(
        self,
        bank_id: str,
        memory_id: str,
        text: Optional[str] = None,
        state: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        self._record("curate", bank_id=bank_id, memory_id=memory_id, text=text, state=state, reason=reason)
        bank = self._bank(bank_id)
        unit = next((u for u in (bank.units.values() if bank else []) if u.id == memory_id), None)
        if unit is None:
            raise KeyError(memory_id)
        if text is not None:
            unit.text = text
        if state is not None:
            unit.state = state
        unit.history.append({"event": "curate", "text": text, "state": state, "reason": reason})

    def memory_history(self, bank_id: str, memory_id: str) -> list[dict[str, Any]]:
        self._record("memory_history", bank_id=bank_id, memory_id=memory_id)
        bank = self._bank(bank_id)
        unit = next((u for u in (bank.units.values() if bank else []) if u.id == memory_id), None)
        return [dict(h) for h in unit.history] if unit else []

    def memory_exists(self, bank_id: str, memory_id: str) -> Optional[bool]:
        self._record("memory_exists", bank_id=bank_id, memory_id=memory_id)
        bank = self._bank(bank_id)
        return any(u.id == memory_id for u in (bank.units.values() if bank else []))

    def get_mental_model(self, bank_id: str, mm_id: str) -> Optional[MentalModel]:
        self._record("get_mental_model", bank_id=bank_id, mm_id=mm_id)
        bank = self._bank(bank_id)
        return bank.mental_models.get(mm_id) if bank else None

    def operation_status(self, bank_id: str, operation_id: str) -> OperationStatus:
        self._record("operation_status", bank_id=bank_id, operation_id=operation_id)
        return self.operations.get(operation_id, "failed")

    def delete_bank(self, bank_id: str) -> None:
        self._record("delete_bank", bank_id=bank_id)
        self.banks.pop(bank_id, None)

    def health(self) -> bool:
        self.calls.append(("health", {}))
        return not self.unavailable
