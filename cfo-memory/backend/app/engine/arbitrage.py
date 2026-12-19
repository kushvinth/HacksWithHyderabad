"""Working-capital arbitrage: early-pay discount vs credit line (spec §8.3, T4.5)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from .money import ZERO, pct2, q2, to_decimal


@dataclass(frozen=True)
class ArbitrageResult:
    amount: Decimal
    discount: Decimal
    discount_days: int
    net_days: int
    credit_apr: Decimal
    implied_apr: Decimal  # full precision rate
    implied_apr_pct: Decimal  # to 0.01%
    saving: Decimal
    net_payable: Decimal
    draw_cost: Decimal
    net_gain: Decimal
    spread: Decimal
    spread_pct: Decimal
    recommend: bool
    blockers: tuple[str, ...]
    inputs: dict


def implied_apr(discount: object, discount_days: int, net_days: int) -> Decimal:
    """d/(1-d) x 365/(Dn-Dd)."""
    d = to_decimal(discount)
    if net_days <= discount_days:
        raise ValueError("net_days must exceed discount_days")
    with localcontext() as ctx:
        ctx.prec = 34
        return d / (1 - d) * Decimal(365) / Decimal(net_days - discount_days)


def evaluate_arbitrage(
    amount: object,
    discount: object,
    discount_days: int,
    net_days: int,
    credit_apr: object,
    credit_headroom: object | None = None,
    min_closing_after_draw: object | None = None,
    floor: object | None = None,
) -> ArbitrageResult:
    """§8.3 numbers plus the recommendation gate (headroom and floor after the draw)."""
    a = q2(amount)
    d = to_decimal(discount)
    r = to_decimal(credit_apr)
    with localcontext() as ctx:
        ctx.prec = 34
        apr = implied_apr(d, discount_days, net_days)
        saving = q2(a * d)
        net_payable = q2(a - saving)
        draw_cost = q2(net_payable * r * Decimal(net_days - discount_days) / Decimal(365))
        net_gain = q2(saving - draw_cost)
        spread = apr - r
    blockers: list[str] = []
    if net_gain <= ZERO:
        blockers.append("no_gain")
    if credit_headroom is not None and q2(credit_headroom) < net_payable:
        blockers.append("insufficient_headroom")
    if min_closing_after_draw is not None and floor is not None and q2(min_closing_after_draw) < q2(floor):
        blockers.append("breaches_floor")
    return ArbitrageResult(
        amount=a, discount=d, discount_days=discount_days, net_days=net_days, credit_apr=r,
        implied_apr=apr, implied_apr_pct=pct2(apr), saving=saving, net_payable=net_payable,
        draw_cost=draw_cost, net_gain=net_gain, spread=spread, spread_pct=pct2(spread),
        recommend=not blockers, blockers=tuple(blockers),
        inputs={
            "amount": str(a), "discount": str(d), "discount_days": discount_days,
            "net_days": net_days, "credit_apr": str(r),
            "formula": "implied_apr = d/(1-d) * 365/(Dn-Dd); draw_cost = net_payable * r * (Dn-Dd)/365",
        },
    )
