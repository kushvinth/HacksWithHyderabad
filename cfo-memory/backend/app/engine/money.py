"""Money helpers (spec §8 preamble, §20): Decimal only, half-up to paise, floats rejected."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
TENTH = Decimal("0.1")
ZERO = Decimal("0.00")


def to_decimal(value: object) -> Decimal:
    """Convert int/str/Decimal to Decimal. Floats and bools are rejected (no binary money)."""
    if isinstance(value, bool):
        raise TypeError("Money cannot be a bool")
    if isinstance(value, float):
        raise TypeError("Money cannot be a float; pass Decimal, int or str")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        try:
            return Decimal(value.strip().replace(",", ""))
        except InvalidOperation as exc:
            raise ValueError(f"Not a decimal amount: {value!r}") from exc
    raise TypeError(f"Cannot convert {type(value).__name__} to Decimal")


def q2(value: object) -> Decimal:
    """Quantise to 0.01 with ROUND_HALF_UP."""
    result = to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)
    return result + ZERO if result == 0 else result  # normalise -0.00


def q1(value: object) -> Decimal:
    """Quantise to 0.1 with ROUND_HALF_UP (buffer days, runway months)."""
    return to_decimal(value).quantize(TENTH, rounding=ROUND_HALF_UP)


def pct2(rate: object) -> Decimal:
    """A rate (0.372448...) as a percentage to 0.01% (37.24)."""
    return (to_decimal(rate) * 100).quantize(CENT, rounding=ROUND_HALF_UP)


def round_half_up_int(value: object) -> int:
    """Round to a whole number, half-up."""
    return int(to_decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def money_str(value: object) -> str:
    """API representation: 2-dp string, e.g. '553696.00'."""
    return format(q2(value), "f")
