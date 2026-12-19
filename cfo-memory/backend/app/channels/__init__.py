"""Messaging channels (§12.5). Only the fixture adapter exists; live WhatsApp is out of scope."""

from __future__ import annotations

from app.channels.fixtures import FixtureMessagingAdapter, FixtureSTT, register_transcript
from app.channels.messaging import InboundMessage, MessagingAdapter, OutboundMessage, SpeechToText

__all__ = [
    "FixtureMessagingAdapter", "FixtureSTT", "InboundMessage", "MessagingAdapter",
    "OutboundMessage", "SpeechToText", "register_transcript",
]
