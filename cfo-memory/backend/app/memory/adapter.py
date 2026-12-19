"""HindsightHttpMemory: MemoryPort over the Hindsight 1.3 REST API (§11).

All calls go through one httpx.Client. Bank ids contain ':' so every path segment is URL-encoded.
Errors and timeouts raise MemoryUnavailable; after 3 consecutive failures a circuit breaker
short-circuits calls for 30 s (§11.9).
"""

from __future__ import annotations

import threading
import time
from typing import Any, Optional
from urllib.parse import quote

import httpx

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

API = "/v1/default"
BREAKER_THRESHOLD = 3
BREAKER_COOLDOWN_S = 30.0


def seg(value: str) -> str:
    """URL-encode one path segment (bank ids like 'msme:org_x' contain ':')."""
    return quote(str(value), safe="")


def _str_metadata(metadata: dict[str, Any]) -> dict[str, str]:
    """Hindsight metadata values must be strings."""
    return {str(k): ("" if v is None else str(v)) for k, v in (metadata or {}).items()}


def _status(raw: Optional[str]) -> OperationStatus:
    if raw in ("completed",):
        return "completed"
    if raw in ("failed", "cancelled", "not_found"):
        return "failed"
    return "pending"


class CircuitBreaker:
    """Open after `threshold` consecutive failures; stays open for `cooldown` seconds."""

    def __init__(self, threshold: int = BREAKER_THRESHOLD, cooldown: float = BREAKER_COOLDOWN_S, clock: Any = time.monotonic) -> None:
        self.threshold = threshold
        self.cooldown = cooldown
        self.clock = clock
        self.failures = 0
        self.opened_at: Optional[float] = None
        self._lock = threading.Lock()

    @property
    def is_open(self) -> bool:
        with self._lock:
            if self.opened_at is None:
                return False
            if self.clock() - self.opened_at >= self.cooldown:
                self.opened_at = None  # half-open: let the next call through
                self.failures = self.threshold - 1
                return False
            return True

    def success(self) -> None:
        with self._lock:
            self.failures = 0
            self.opened_at = None

    def failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened_at = self.clock()


class HindsightHttpMemory:
    """MemoryPort implementation against a Hindsight server."""

    def __init__(
        self,
        base_url: str = "http://localhost:8888",
        api_key: str = "",
        read_timeout: float = 2.0,
        reflect_timeout: float = 600.0,
        transport: Optional[httpx.BaseTransport] = None,
        breaker: Optional[CircuitBreaker] = None,
        write_timeout: float = 30.0,
    ) -> None:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self.base_url = (base_url or "http://localhost:8888").rstrip("/")
        self.read_timeout = float(read_timeout)
        self.reflect_timeout = float(reflect_timeout)
        self.write_timeout = float(write_timeout)
        self.breaker = breaker or CircuitBreaker()
        self.client = httpx.Client(base_url=self.base_url, headers=headers, transport=transport, timeout=self.write_timeout)

    @classmethod
    def from_settings(cls, cfg: Any) -> "HindsightHttpMemory":
        return cls(
            base_url=getattr(cfg, "hindsight_base_url", "http://localhost:8888"),
            api_key=getattr(cfg, "hindsight_api_key", ""),
            read_timeout=getattr(cfg, "hindsight_read_timeout_s", 2.0),
            reflect_timeout=getattr(cfg, "hindsight_reflect_timeout_s", 600.0),
        )

    # -- transport -------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        allow_404: bool = False,
    ) -> Any:
        if self.breaker.is_open:
            raise MemoryUnavailable("Hindsight circuit open")
        try:
            resp = self.client.request(method, path, json=json, params=params, timeout=timeout or self.write_timeout)
        except httpx.HTTPError as exc:
            self.breaker.failure()
            raise MemoryUnavailable(f"{method} {path}: {exc.__class__.__name__}") from exc
        if allow_404 and resp.status_code == 404:
            self.breaker.success()
            return None
        if resp.status_code >= 500:
            self.breaker.failure()
            raise MemoryUnavailable(f"{method} {path}: HTTP {resp.status_code}")
        if resp.status_code >= 400:
            # A client error is our bug, not an outage: do not trip the breaker.
            self.breaker.success()
            raise MemoryUnavailable(f"{method} {path}: HTTP {resp.status_code} {resp.text[:300]}")
        self.breaker.success()
        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError:
            return {}

    def _bank(self, bank_id: str) -> str:
        return f"{API}/banks/{seg(bank_id)}"

    def _kb(self, kb_id: str) -> str:
        return f"{API}/knowledge-banks/{seg(kb_id)}"

    # -- provisioning ----------------------------------------------------
    def create_bank(self, bank_id: str, name: str) -> dict[str, Any]:
        return self._request("PUT", self._bank(bank_id), json={"name": name})

    def import_template(self, bank_id: str, manifest: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
        params = {"dry_run": "true"} if dry_run else None
        return self._request("POST", f"{self._bank(bank_id)}/import", json=manifest, params=params)

    def ensure_kb(self, kb_id: str) -> None:
        existing = self._request("GET", self._kb(kb_id), timeout=self.read_timeout, allow_404=True)
        if existing is None:
            self._request("POST", f"{API}/knowledge-banks", json={"bank_id": kb_id})

    def ensure_banks(self, org_id: str, name: str) -> tuple[str, str]:
        mb, kb = memory_bank_id(org_id), knowledge_bank_id(org_id)
        self.create_bank(mb, name)
        self.ensure_kb(kb)
        return mb, kb

    def delete_bank(self, bank_id: str) -> None:
        if bank_id.startswith("kb:"):
            self._request("DELETE", self._kb(bank_id), allow_404=True)
        else:
            self._request("DELETE", self._bank(bank_id), allow_404=True)

    # -- writes ----------------------------------------------------------
    @staticmethod
    def retain_payload(items: list[RetainItem], async_: bool = True) -> dict[str, Any]:
        out = []
        for it in items:
            row: dict[str, Any] = {
                "content": it.content,
                "timestamp": it.timestamp,
                "context": it.context,
                "metadata": _str_metadata(it.metadata),
                "document_id": it.document_id,
                "tags": list(it.tags),
                "update_mode": it.update_mode,
            }
            out.append(row)
        return {"items": out, "async": bool(async_)}

    def retain(self, bank_id: str, items: list[RetainItem], async_: bool = True) -> RetainResult:
        data = self._request("POST", f"{self._bank(bank_id)}/memories", json=self.retain_payload(items, async_))
        op = (data or {}).get("operation_id")
        if not op:
            ops = (data or {}).get("operation_ids") or []
            op = ops[0] if ops else None
        return RetainResult(operation_id=op)

    def curate(
        self,
        bank_id: str,
        memory_id: str,
        text: Optional[str] = None,
        state: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        body: dict[str, Any] = {}
        if text is not None:
            body["text"] = text
        if state is not None:
            body["state"] = state
        if reason is not None:
            body["reason"] = reason
        found = self._request("PATCH", f"{self._bank(bank_id)}/memories/{seg(memory_id)}", json=body, allow_404=True)
        if found is None:
            # Unknown memory: a permanent failure (the outbox dead-letters KeyError at once), not an outage.
            raise KeyError(memory_id)

    def memory_exists(self, bank_id: str, memory_id: str) -> Optional[bool]:
        """True/False when Hindsight answers; raises MemoryUnavailable when it cannot be asked."""
        data = self._request(
            "GET", f"{self._bank(bank_id)}/memories/{seg(memory_id)}", timeout=min(self.read_timeout, 2.0),
            allow_404=True,
        )
        return data is not None

    def kb_ingest(
        self, kb_id: str, document_id: str, filename: str, content: bytes, tags: Optional[list[str]] = None
    ) -> str:
        try:
            text = content.decode("utf-8") if isinstance(content, (bytes, bytearray)) else str(content)
        except UnicodeDecodeError as exc:
            raise MemoryUnavailable("kb_ingest supports text documents only") from exc
        body = {"items": [{"document_id": document_id, "text": text, "filename": filename, "tags": list(tags or [])}], "async": True}
        data = self._request("POST", f"{self._kb(kb_id)}/ingest", json=body)
        ids = (data or {}).get("document_ids") or [document_id]
        return ids[0]

    # -- reads -----------------------------------------------------------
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
        body: dict[str, Any] = {"query": query, "max_tokens": max_tokens}
        if types:
            body["types"] = list(types)
        if tags:
            body["tags"] = list(tags)
            body["tags_match"] = tags_match
        data = self._request("POST", f"{self._bank(bank_id)}/memories/recall", json=body, timeout=timeout or self.read_timeout)
        hits = []
        for r in (data or {}).get("results") or []:
            hits.append(
                MemoryHit(
                    id=str(r.get("id")),
                    text=r.get("text") or "",
                    type=r.get("type") or "world",
                    tags=tuple(r.get("tags") or ()),
                    occurred_start=r.get("occurred_start") or r.get("mentioned_at"),
                    document_id=r.get("document_id"),
                    proof_count=int(r.get("proof_count") or len(r.get("source_fact_ids") or []) or 1),
                    metadata=dict(r.get("metadata") or {}),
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
        body: dict[str, Any] = {"query": query}
        if include_facts:
            body["include"] = {"facts": {}}
        if response_schema is not None:
            body["response_schema"] = response_schema
        data = self._request("POST", f"{self._bank(bank_id)}/reflect", json=body, timeout=timeout or self.reflect_timeout) or {}
        based = data.get("based_on") or {}
        ids: list[str] = []
        if isinstance(based, dict):
            for group in ("memories", "mental_models"):
                for m in based.get(group) or []:
                    mid = m.get("id") if isinstance(m, dict) else m
                    if mid:
                        ids.append(str(mid))
        elif isinstance(based, list):
            ids = [str(m.get("id") if isinstance(m, dict) else m) for m in based]
        is_stale = any(
            isinstance(m, dict) and m.get("is_stale") for m in (based.get("mental_models") or [] if isinstance(based, dict) else [])
        )
        return ReflectResult(
            text=data.get("text") or "",
            based_on_ids=tuple(ids),
            structured=data.get("structured_output"),
            is_stale=bool(is_stale),
        )

    def kb_search(self, kb_id: str, query: str, timeout: float = 2.0) -> list[KBHit]:
        data = self._request("POST", f"{self._kb(kb_id)}/search", json={"query": query}, timeout=timeout or self.read_timeout)
        hits = []
        for r in (data or {}).get("results") or []:
            hits.append(
                KBHit(
                    document_id=str(r.get("document_id")),
                    title=r.get("filename") or str(r.get("document_id")),
                    text=r.get("text") or "",
                    score=float(r.get("score") or 0.0),
                )
            )
        return hits

    def memory_history(self, bank_id: str, memory_id: str) -> list[dict[str, Any]]:
        data = self._request(
            "GET", f"{self._bank(bank_id)}/memories/{seg(memory_id)}/history", timeout=self.read_timeout, allow_404=True
        )
        if data is None:
            return []
        if isinstance(data, list):
            return [dict(x) for x in data if isinstance(x, dict)]
        return [dict(x) for x in (data.get("history") or data.get("items") or []) if isinstance(x, dict)]

    def get_mental_model(self, bank_id: str, mm_id: str) -> Optional[MentalModel]:
        data = self._request(
            "GET", f"{self._bank(bank_id)}/mental-models/{seg(mm_id)}", timeout=min(self.read_timeout, 1.0), allow_404=True
        )
        if not data:
            return None
        return MentalModel(
            id=str(data.get("id") or mm_id),
            name=data.get("name") or mm_id,
            content=data.get("content") or "",
            is_stale=bool(data.get("is_stale")),
        )

    def operation_status(self, bank_id: str, operation_id: str) -> OperationStatus:
        data = self.operation_detail(bank_id, operation_id)
        return _status((data or {}).get("status"))

    def operation_detail(self, bank_id: str, operation_id: str) -> dict[str, Any]:
        """Raw operation status (result_metadata may carry a memory unit count)."""
        data = self._request(
            "GET", f"{self._bank(bank_id)}/operations/{seg(operation_id)}", timeout=self.read_timeout, allow_404=True
        )
        return data or {"status": "not_found"}

    HEALTH_TTL_S = 5.0

    def health(self) -> bool:
        """Live probe, fed into the circuit breaker (§11.9) and cached for HEALTH_TTL_S.

        memory_status() calls this on most responses; without the cache and breaker an unreachable
        Hindsight would cost every request a full read timeout (§4's 300 ms budget)."""
        if self.breaker.is_open:
            return False
        now = self.breaker.clock()
        cached = getattr(self, "_health_cache", None)
        if cached is not None and now - cached[0] < self.HEALTH_TTL_S:
            return cached[1]
        try:
            resp = self.client.get("/health", timeout=self.read_timeout)
            ok = resp.status_code < 400
        except httpx.HTTPError:
            ok = False
        if ok:
            self.breaker.success()
        else:
            self.breaker.failure()
        self._health_cache = (now, ok)
        return ok

    def close(self) -> None:
        self.client.close()
