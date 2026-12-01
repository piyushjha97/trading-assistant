from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Literal

from pydantic import BaseModel

PAPER_COST_BPS = Decimal("15")


class TradeLevels(BaseModel):
    entry_trigger: Decimal
    entry_limit: Decimal
    target: Decimal
    stop: Decimal
    net_reward_to_risk: Decimal


def calculate_trade_levels(
    side: Literal["BUY", "SELL"], extreme: Decimal, atr: Decimal, tick_size: Decimal,
) -> TradeLevels | None:
    if any(not value.is_finite() or value <= 0 for value in (extreme, atr, tick_size)):
        return None
    direction = 1 if side == "BUY" else -1
    rounding = ROUND_CEILING if side == "BUY" else ROUND_FLOOR
    trigger = ((extreme + direction * tick_size) / tick_size).to_integral_value(rounding=rounding) * tick_size
    atr_ticks = max(1, (atr / tick_size).to_integral_value(rounding=ROUND_CEILING))
    risk = atr_ticks * tick_size
    band = (atr_ticks // 4) * tick_size
    limit = trigger + direction * band
    stop = trigger - direction * risk
    target = limit + direction * (risk + band) * 2
    estimated_cost = limit * PAPER_COST_BPS / 10_000
    net_reward = abs(target - limit) - estimated_cost
    net_risk = abs(limit - stop) + estimated_cost
    if min(trigger, limit, stop, target) <= 0 or net_reward < Decimal("1.5") * net_risk:
        return None
    return TradeLevels(
        entry_trigger=trigger, entry_limit=limit, target=target, stop=stop,
        net_reward_to_risk=net_reward / net_risk,
    )
