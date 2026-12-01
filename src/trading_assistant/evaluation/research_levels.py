from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime

from trading_assistant.analytics.indicators import IndicatorSnapshot
from trading_assistant.evaluation.levels import TradeLevels, calculate_trade_levels
from trading_assistant.market_data.candle_eligibility import MARKET_TIMEZONE


class ResearchLevels(TradeLevels):
    valid_until: AwareDatetime


def research_levels(
    side: Literal["BUY", "SELL"], indicators: IndicatorSnapshot, tick_size: Decimal | None,
    cutoff: datetime, now: datetime, horizon: str,
) -> tuple[ResearchLevels | None, str | None]:
    bar = indicators.last_candle_at
    if bar is None:
        return None, "No completed candle is available for a trade plan."

    if horizon == "intraday":
        local = now.astimezone(MARKET_TIMEZONE)
        session_end = datetime.combine(local.date(), time(15, 15), MARKET_TIMEZONE)
        valid_until = min(bar + timedelta(hours=1), session_end)
        if (
            bar.astimezone(MARKET_TIMEZONE).date() != local.date()
            or not bar + timedelta(minutes=17) <= now < min(bar + timedelta(minutes=32), valid_until)
        ):
            return None, "The latest 15-minute candle is too old or the intraday session has ended."
    else:
        # Reassess swing levels daily instead of carrying a stale entry across sessions.
        valid_until = cutoff + timedelta(days=1)
        if now >= valid_until:
            return None, "The swing analysis needs a fresh snapshot."

    extreme = indicators.high if side == "BUY" else indicators.low
    if extreme is None or indicators.atr is None or tick_size is None:
        return None, "The candle high or low, ATR, or exchange tick size is unavailable."
    levels = calculate_trade_levels(side, extreme, indicators.atr, tick_size)
    if levels is None:
        return None, "The entry, stop, and target did not pass the after-cost risk/reward check."
    return ResearchLevels(**levels.model_dump(), valid_until=valid_until), None
