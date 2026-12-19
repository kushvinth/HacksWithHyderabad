"""Fixture messaging adapter: text or .ogg voice notes, fixture STT by sha256, replies logged only."""

from __future__ import annotations

import hashlib
from typing import Optional

from app.channels.messaging import InboundMessage, OutboundMessage

# sha256(audio bytes) -> transcript. Seed/demo code registers fixture voice notes here.
FIXTURE_TRANSCRIPTS: dict[str, str] = {}


def register_transcript(audio: bytes | str, transcript: str) -> str:
    """Register a fixture transcript for audio bytes (or a precomputed sha256 hex). Returns the sha256."""
    sha = audio if isinstance(audio, str) else hashlib.sha256(audio).hexdigest()
    FIXTURE_TRANSCRIPTS[sha] = transcript
    return sha


class FixtureSTT:
    """Pluggable STT stand-in: looks the audio up by sha256."""

    def __init__(self, transcripts: Optional[dict[str, str]] = None) -> None:
        self.transcripts = transcripts if transcripts is not None else FIXTURE_TRANSCRIPTS

    def transcribe(self, audio: bytes, sha256: str) -> Optional[str]:
        return self.transcripts.get(sha256)


class FixtureMessagingAdapter:
    """Every message is channel_mode 'fixture'; send() only records the rendered reply."""

    channel_mode = "fixture"

    def __init__(self, stt: Optional[FixtureSTT] = None) -> None:
        self.stt = stt or FixtureSTT()
        self.sent: list[OutboundMessage] = []

    def receive(
        self, text: Optional[str] = None, audio: Optional[bytes] = None, transcript: Optional[str] = None
    ) -> InboundMessage:
        if audio is not None:
            sha = hashlib.sha256(audio).hexdigest()
            if transcript:
                return InboundMessage(text=transcript.strip(), kind="audio", channel_mode=self.channel_mode,
                                      audio_sha256=sha, transcript_source="provided")
            found = self.stt.transcribe(audio, sha)
            if found is None:
                raise LookupError(f"no fixture transcript for audio sha256 {sha}")
            return InboundMessage(text=found.strip(), kind="audio", channel_mode=self.channel_mode,
                                  audio_sha256=sha, transcript_source="fixture")
        if text is None or not text.strip():
            raise ValueError("message needs text or audio")
        return InboundMessage(text=text.strip(), kind="text", channel_mode=self.channel_mode)

    def send(self, text: str) -> OutboundMessage:
        msg = OutboundMessage(text=text, channel_mode=self.channel_mode, delivered=False)
        self.sent.append(msg)
        return msg
