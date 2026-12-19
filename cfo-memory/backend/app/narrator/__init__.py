"""Deterministic narration from engine output (spec §17.1). No LLM computes a number."""
from __future__ import annotations

from .templates import (
    call_script,
    format_date,
    format_inr,
    format_inr_compact,
    reason_breach,
    reason_protected_at_risk,
    reason_safe,
    reason_statutory,
    weekly_brief_text,
)

__all__ = [
    "call_script", "format_date", "format_inr", "format_inr_compact", "reason_breach",
    "reason_protected_at_risk", "reason_safe", "reason_statutory", "weekly_brief_text",
]
