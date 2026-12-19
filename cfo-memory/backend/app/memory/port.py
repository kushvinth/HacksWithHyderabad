"""MemoryPort: the only interface services use to talk to Hindsight (§11)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional, Protocol, runtime_checkable

UpdateMode = Literal["replace", "append"]
TagsMatch = Literal["any", "all", "any_strict", "all_strict"]
OperationStatus = Literal["pending", "completed", "failed"]


class MemoryUnavailable(Exception):
    """Hindsight timed out or errored; callers degrade (memory_status='degraded')."""


@dataclass(frozen=True)
class RetainItem:
    content: str
    document_id: str
    timestamp: str  # ISO business date/time of the event, never wall-clock
    context: str = ""
    tags: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
    update_mode: UpdateMode = "replace"


@dataclass(frozen=True)
class RetainResult:
    operation_id: Optional[str]


@dataclass(frozen=True)
class MemoryHit:
    id: str
    text: str
    type: str = "world"
    tags: tuple[str, ...] = ()
    occurred_start: Optional[str] = None
    document_id: Optional[str] = None
    proof_count: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReflectResult:
    text: str
    based_on_ids: tuple[str, ...] = ()
    structured: Optional[dict[str, Any]] = None
    is_stale: bool = False


@dataclass(frozen=True)
class KBHit:
    document_id: str
    title: str
    text: str
    score: float


@dataclass(frozen=True)
class MentalModel:
    id: str
    name: str
    content: str
    is_stale: bool = False


def memory_bank_id(org_id: str) -> str:
    return f"msme:{org_id}"


def knowledge_bank_id(org_id: str) -> str:
    return f"kb:{org_id}"


@runtime_checkable
class MemoryPort(Protocol):
    def ensure_banks(self, org_id: str, name: str) -> tuple[str, str]:
        """Idempotently create ('msme:{org_id}', 'kb:{org_id}') and return their ids."""
        ...

    def retain(self, bank_id: str, items: list[RetainItem], async_: bool = True) -> RetainResult: ...

    def recall(
        self,
        bank_id: str,
        query: str,
        tags: Optional[list[str]] = None,
        tags_match: TagsMatch = "any",
        types: Optional[list[str]] = None,
        max_tokens: int = 2048,
        timeout: float = 2.0,
    ) -> list[MemoryHit]: ...

    def reflect(
        self,
        bank_id: str,
        query: str,
        response_schema: Optional[dict[str, Any]] = None,
        include_facts: bool = True,
        timeout: float = 600.0,
    ) -> ReflectResult: ...

    def kb_ingest(
        self, kb_id: str, document_id: str, filename: str, content: bytes, tags: Optional[list[str]] = None
    ) -> str: ...

    def kb_search(self, kb_id: str, query: str, timeout: float = 2.0) -> list[KBHit]: ...

    def curate(
        self,
        bank_id: str,
        memory_id: str,
        text: Optional[str] = None,
        state: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None: ...

    def memory_history(self, bank_id: str, memory_id: str) -> list[dict[str, Any]]: ...

    def get_mental_model(self, bank_id: str, mm_id: str) -> Optional[MentalModel]: ...

    def operation_status(self, bank_id: str, operation_id: str) -> OperationStatus: ...

    def delete_bank(self, bank_id: str) -> None: ...

    def health(self) -> bool: ...
