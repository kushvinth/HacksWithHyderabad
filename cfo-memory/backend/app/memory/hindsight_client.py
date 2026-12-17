from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol, Sequence

SECRET_PATTERNS = (
    re.compile(r"sk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9_-]{12,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE),
)


def contains_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS)


@dataclass(frozen=True)
class MemoryEpisode:
    bank_id: str
    content: str
    metadata: dict[str, str]
    source_record_ids: tuple[str, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class HindsightAdapter(Protocol):
    def retain(
        self,
        tenant_id: str,
        content: str,
        source_record_ids: Sequence[str],
        metadata: dict[str, str] | None = None,
    ) -> MemoryEpisode: ...

    def recall(self, tenant_id: str, query: str, limit: int = 5) -> list[MemoryEpisode]: ...

    def reflect(self, tenant_id: str, question: str) -> dict[str, object]: ...


def bank_id_for_tenant(tenant_id: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]", "", tenant_id)
    if not clean:
        raise ValueError("Invalid tenant_id for Hindsight bank isolation")
    return f"cfo-memory-{clean}"


class InMemoryHindsightClient:
    """Deterministic per-tenant Hindsight adapter for local tests & replay."""

    def __init__(self) -> None:
        self._banks: dict[str, list[MemoryEpisode]] = {}

    def retain(
        self,
        tenant_id: str,
        content: str,
        source_record_ids: Sequence[str],
        metadata: dict[str, str] | None = None,
    ) -> MemoryEpisode:
        if contains_secret(content):
            raise ValueError("Refusing to retain potential credential/secret in Hindsight")
        bank = bank_id_for_tenant(tenant_id)
        ep = MemoryEpisode(
            bank_id=bank,
            content=content,
            metadata=dict(metadata or {}),
            source_record_ids=tuple(source_record_ids),
        )
        self._banks.setdefault(bank, []).append(ep)
        return ep

    def recall(self, tenant_id: str, query: str, limit: int = 5) -> list[MemoryEpisode]:
        bank = bank_id_for_tenant(tenant_id)
        episodes = self._banks.get(bank, [])
        tokens = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        scored = []
        for ep in episodes:
            hay = ep.content.lower()
            score = sum(1 for tok in tokens if tok in hay)
            if score > 0 or not tokens:
                scored.append((score, ep.created_at, ep))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [ep for _, _, ep in scored[:limit]]

    def reflect(self, tenant_id: str, question: str) -> dict[str, object]:
        matches = self.recall(tenant_id, question, limit=8)
        return {
            "bank_id": bank_id_for_tenant(tenant_id),
            "question": question,
            "supporting_episodes": [
                {
                    "content": m.content,
                    "source_record_ids": list(m.source_record_ids),
                    "metadata": m.metadata,
                }
                for m in matches
            ],
        }
