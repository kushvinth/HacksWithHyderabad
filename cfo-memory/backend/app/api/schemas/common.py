"""Shared API schema helpers: Money serialises Decimal as a 2-dp string."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, BeforeValidator, PlainSerializer

_CENT = Decimal("0.01")


def to_money_str(value: Any) -> Optional[str]:
    """Decimal/int/str -> '553696.00'. None -> None. Floats are rejected."""
    if value is None:
        return None
    if isinstance(value, float):
        raise TypeError("money must not be float")
    return f"{Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP):.2f}"


def _to_decimal(value: Any) -> Any:
    if isinstance(value, float):
        raise ValueError("money must be a string or integer, not float")
    if isinstance(value, (int, str)) and not isinstance(value, bool):
        return Decimal(str(value))
    return value


Money = Annotated[
    Decimal,
    BeforeValidator(_to_decimal),
    PlainSerializer(lambda v: to_money_str(v), return_type=str, when_used="always"),
]
OptionalMoney = Optional[Money]
MemoryStatus = Literal["ok", "syncing", "degraded"]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """List envelope {items, next_cursor} (spec §19)."""

    items: list[T]
    next_cursor: Optional[str] = None


def iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None
