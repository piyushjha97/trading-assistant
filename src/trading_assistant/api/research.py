from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from trading_assistant.analytics.technical_evidence import build_technical_evidence, technical_window_start
from trading_assistant.llm.hosted_signal import HostedSignalModel
from trading_assistant.llm.research import ResearchReport, run_research
from trading_assistant.market_context import EventRequest, MarketContextService, SourceResult
from trading_assistant.market_context.kite import KiteMarketContextProvider
from trading_assistant.market_context.window import SECTOR_BY_LISTING, comparison_window
from trading_assistant.market_data.kite_provider import KiteProviderError
from trading_assistant.market_data.models import CandleInterval, Exchange
from trading_assistant.research_fundamentals import filing_evidence

router = APIRouter()


class ResearchRequest(BaseModel):
    exchange: Exchange
    symbol: str = Field(pattern=r"^[A-Z0-9&_-]{1,32}$")
    horizon: Literal["intraday", "swing"]


@router.post("/api/v1/research", response_model=ResearchReport)
def research(body: ResearchRequest, request: Request, response: Response) -> ResearchReport:
    response.headers["Cache-Control"] = "no-store"
    model = request.app.state.signal_model
    if not isinstance(model, HostedSignalModel):
        return ResearchReport(
            as_of=datetime.now(timezone.utc), last_bar=None,
            explanation="Enable Groq or OpenAI in the backend to run AI analysis.",
            news_coverage="not_loaded", market_coverage="not_loaded", fundamentals_coverage="not_connected",
        )

    cutoff = datetime.now(timezone.utc)
    interval = CandleInterval.FIFTEEN_MINUTE if body.horizon == "intraday" else CandleInterval.DAY
    provider = request.app.state.kite_provider
    batch = provider.candles(
        exchange=body.exchange, symbol=body.symbol, interval=interval,
        start=technical_window_start(interval, cutoff), end=cutoff,
    )
    try:
        technical = build_technical_evidence(batch, cutoff)
        window = comparison_window(batch, cutoff)
    except ValueError:
        raise HTTPException(status_code=502, detail="Kite returned invalid analysis candles.") from None

    market = KiteMarketContextProvider(provider, SECTOR_BY_LISTING, stock_batch=batch).fetch(window) if window else None
    news = _news(request, body, cutoff)
    listing = f"{body.exchange}:{body.symbol}"
    fundamentals_status, fundamentals = filing_evidence(request.app.state.research_fundamentals_file, listing, cutoff)
    report = ResearchReport(
        as_of=cutoff, last_bar=technical.snapshot.last_candle_at, explanation="Analysis unavailable.",
        news_coverage=news.status, market_coverage=market.status if market else "unavailable",
        fundamentals_coverage=fundamentals_status,
    )
    evidence = {}
    if technical.status == "ready":
        for field in ("close", "sma", "ema", "rsi", "atr", "adx", "relative_volume", "prior_range_high", "prior_range_low"):
            value = getattr(technical.snapshot, field)
            if value is not None:
                evidence[field] = str(value)
        if market:
            evidence.update({metric.kind: str(metric.value) for metric in market.metrics})
        evidence.update(fundamentals)
    return run_research(model, listing, body.horizon, evidence, news.items, report)


def _news(request: Request, body: ResearchRequest, cutoff: datetime) -> SourceResult:
    source = getattr(request.app.state, "news_provider", None)
    if source is None:
        return SourceResult(status="not_configured")
    if not request.app.state.research_send_news:
        return SourceResult(status="not_permitted")
    try:
        listings = request.app.state.kite_provider.search_instruments(body.symbol, body.exchange, limit=1)
    except KiteProviderError:
        return SourceResult(status="unavailable")
    events = EventRequest(
        exchange=body.exchange, symbol=body.symbol,
        company_name=listings[0].name if listings and listings[0].symbol == body.symbol else None,
        cutoff=cutoff, event_from=cutoff - timedelta(days=2 if body.horizon == "intraday" else 14),
    )
    return MarketContextService(news=source).fetch_news(events, live=True)
