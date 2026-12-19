"""Messaging adapter interface (§12.5): receive(text | audio) and send(text)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


@dataclass(frozen=True)
class InboundMessage:
    """A received message; audio is reduced to its sha256 and a transcript."""

    text: str
    kind: str  # 'text' | 'audio'
    channel_mode: str  # 'fixture' | 'live'
    audio_sha256: Optional[str] = None
    transcript_source: Optional[str] = None  # 'provided' | 'fixture' | None


@dataclass(frozen=True)
class OutboundMessage:
    """A reply that was rendered and logged; never delivered externally in this build."""

    text: str
    channel_mode: str
    delivered: bool = False
    meta: dict = field(default_factory=dict)


@runtime_checkable
class SpeechToText(Protocol):
    def transcribe(self, audio: bytes, sha256: str) -> Optional[str]: ...


@runtime_checkable
class MessagingAdapter(Protocol):
    channel_mode: str

    def receive(
        self, text: Optional[str] = None, audio: Optional[bytes] = None, transcript: Optional[str] = None
    ) -> InboundMessage: ...

    def send(self, text: str) -> OutboundMessage: ...
