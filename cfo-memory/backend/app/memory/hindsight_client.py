from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Protocol, Sequence

SECRET_PATTERNS = (
    re.compile(r"sk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9_-]{12,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE),
)


def contains_secret(text: str) -> bool:
    """Return True if text appears to contain an API key, token, or bearer secret."""
    return any(p.search(text) for p in SECRET_PATTERNS)


def _assert_no_secrets(content: str, metadata: dict[str, str] | None) -> None:
    if contains_secret(content):
        raise ValueError("Refusing to retain potential credential/secret in Hindsight")
    if metadata:
        for key, value in metadata.items():
            if contains_secret(str(key)) or contains_secret(str(value)):
                raise ValueError("Refusing to retain potential credential/secret in Hindsight metadata")


@dataclass(frozen=True)
class MemoryEpisode:
    bank_id: str
    content: str
    metadata: dict[str, str]
    source_record_ids: tuple[str, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    fact_key: str | None = None
    superseded: bool = False


class HindsightAdapter(Protocol):
    def retain(
        self,
        tenant_id: str,
        content: str,
        source_record_ids: Sequence[str],
        metadata: dict[str, str] | None = None,
        fact_key: str | None = None,
    ) -> MemoryEpisode: ...

    def recall(
        self,
        tenant_id: str,
        query: str,
        limit: int = 5,
        include_superseded: bool = False,
    ) -> list[MemoryEpisode]: ...

    def reflect(
        self,
        tenant_id: str,
        question: str,
        include_superseded: bool = False,
    ) -> dict[str, object]: ...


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
        fact_key: str | None = None,
    ) -> MemoryEpisode:
        _assert_no_secrets(content, metadata)
        bank = bank_id_for_tenant(tenant_id)
        if fact_key is not None and bank in self._banks:
            self._banks[bank] = [
                replace(existing, superseded=True)
                if existing.fact_key == fact_key and not existing.superseded
                else existing
                for existing in self._banks[bank]
            ]
        ep = MemoryEpisode(
            bank_id=bank,
            content=content,
            metadata=dict(metadata or {}),
            source_record_ids=tuple(source_record_ids),
            fact_key=fact_key,
            superseded=False,
        )
        self._banks.setdefault(bank, []).append(ep)
        return ep

    def recall(
        self,
        tenant_id: str,
        query: str,
        limit: int = 5,
        include_superseded: bool = False,
    ) -> list[MemoryEpisode]:
        bank = bank_id_for_tenant(tenant_id)
        episodes = self._banks.get(bank, [])
        tokens = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        scored: list[tuple[int, datetime, MemoryEpisode]] = []
        for ep in episodes:
            if ep.superseded and not include_superseded:
                continue
            hay = ep.content.lower()
            score = sum(1 for tok in tokens if tok in hay)
            if score > 0 or not tokens:
                scored.append((score, ep.created_at, ep))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [ep for _, _, ep in scored[:limit]]

    def reflect(
        self,
        tenant_id: str,
        question: str,
        include_superseded: bool = False,
    ) -> dict[str, object]:
        matches = self.recall(
            tenant_id,
            question,
            limit=8,
            include_superseded=include_superseded,
        )
        return {
            "bank_id": bank_id_for_tenant(tenant_id),
            "question": question,
            "supporting_episodes": [
                {
                    "content": m.content,
                    "source_record_ids": list(m.source_record_ids),
                    "metadata": m.metadata,
                    "fact_key": m.fact_key,
                    "superseded": m.superseded,
                }
                for m in matches
            ],
        }


class HttpHindsightClient:
    """Stdlib urllib HTTP client targeting Hindsight `/v1/default/banks/{bank_id}/memories`."""

    def __init__(
        self,
        base_url: str = "http://localhost:8888",
        api_key: str = "",
        timeout: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    def _post_json(self, path: str, payload: dict[str, Any]) -> Any:
        url = f"{self._base_url}{path}"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

    @staticmethod
    def _parse_episode(bank: str, item: dict[str, Any]) -> MemoryEpisode:
        raw_meta = item.get("metadata")
        meta: dict[str, str] = (
            {str(k): str(v) for k, v in raw_meta.items()} if isinstance(raw_meta, dict) else {}
        )
        raw_sources = item.get("source_record_ids")
        if isinstance(raw_sources, list):
            sources = tuple(str(s) for s in raw_sources)
        elif item.get("document_id"):
            sources = (str(item["document_id"]),)
        else:
            sources = ()
        fact_key = item.get("fact_key") or meta.get("fact_key")
        superseded = bool(item.get("superseded", False))
        return MemoryEpisode(
            bank_id=bank,
            content=str(item.get("content", item.get("text", ""))),
            metadata=meta,
            source_record_ids=sources,
            fact_key=str(fact_key) if fact_key is not None else None,
            superseded=superseded,
        )

    def retain(
        self,
        tenant_id: str,
        content: str,
        source_record_ids: Sequence[str],
        metadata: dict[str, str] | None = None,
        fact_key: str | None = None,
    ) -> MemoryEpisode:
        _assert_no_secrets(content, metadata)
        bank = bank_id_for_tenant(tenant_id)
        meta = dict(metadata or {})
        item_payload: dict[str, Any] = {
            "content": content,
            "metadata": meta,
            "source_record_ids": list(source_record_ids),
        }
        if source_record_ids:
            item_payload["document_id"] = source_record_ids[0]
        if fact_key is not None:
            item_payload["fact_key"] = fact_key
            meta.setdefault("fact_key", fact_key)

        self._post_json(f"/v1/default/banks/{bank}/memories", {"items": [item_payload]})
        return MemoryEpisode(
            bank_id=bank,
            content=content,
            metadata=dict(metadata or {}),
            source_record_ids=tuple(source_record_ids),
            fact_key=fact_key,
            superseded=False,
        )

    def recall(
        self,
        tenant_id: str,
        query: str,
        limit: int = 5,
        include_superseded: bool = False,
    ) -> list[MemoryEpisode]:
        bank = bank_id_for_tenant(tenant_id)
        data = self._post_json(
            f"/v1/default/banks/{bank}/memories/recall",
            {
                "query": query,
                "limit": limit,
                "include_superseded": include_superseded,
            },
        )
        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            raw_items = data.get("results") or data.get("memories") or data.get("items") or []
        else:
            raw_items = []

        episodes: list[MemoryEpisode] = []
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            ep = self._parse_episode(bank, entry)
            if ep.superseded and not include_superseded:
                continue
            episodes.append(ep)
        return episodes[:limit]

    def reflect(
        self,
        tenant_id: str,
        question: str,
        include_superseded: bool = False,
    ) -> dict[str, object]:
        bank = bank_id_for_tenant(tenant_id)
        data = self._post_json(
            f"/v1/default/banks/{bank}/memories/reflect",
            {
                "query": question,
                "include_superseded": include_superseded,
            },
        )
        raw_eps = []
        if isinstance(data, dict):
            raw_eps = (
                data.get("supporting_episodes")
                or data.get("results")
                or data.get("memories")
                or []
            )
        supporting: list[dict[str, object]] = []
        for entry in raw_eps:
            if not isinstance(entry, dict):
                continue
            ep = self._parse_episode(bank, entry)
            if ep.superseded and not include_superseded:
                continue
            supporting.append(
                {
                    "content": ep.content,
                    "source_record_ids": list(ep.source_record_ids),
                    "metadata": ep.metadata,
                    "fact_key": ep.fact_key,
                    "superseded": ep.superseded,
                }
            )
        result: dict[str, object] = {
            "bank_id": bank,
            "question": question,
            "supporting_episodes": supporting,
        }
        if isinstance(data, dict) and "text" in data:
            result["text"] = data["text"]
        return result
