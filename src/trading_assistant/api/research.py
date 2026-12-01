from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from trading_assistant.analytics.technical_evidence import build_technical_evidence, technical_window_start
from trading_assistant.evaluation.research_levels import research_levels
from trading_assistant.llm.discovery import DiscoveryResult, discover_sources
from trading_assistant.llm.groq_signal import DEFAULT_GROQ_MODEL, GroqSignalModel
from trading_assistant.llm.hosted_signal import HostedSignalModel
from trading_assistant.llm.research import ResearchReport, run_research
from trading_assistant.market_context import EventRequest, MarketContextService, SourceResult
from trading_assistant.market_context.kite import KiteMarketContextProvider
from trading_assistant.market_context.window import SECTOR_BY_LISTING, comparison_window
from trading_assistant.market_data.kite_provider import KiteProviderError
from trading_assistant.market_data.models import CandleInterval, Exchange
from trading_assistant.config import get_settings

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
    listing = f"{body.exchange}:{body.symbol}"
    discovered = DiscoveryResult()
    if isinstance(model, GroqSignalModel) and technical.status == "ready":
        settings = get_settings()
        company = _company_name(request, body)
        api_key = settings.groq_api_key.get_secret_value()
        if company and api_key:
            discovered = discover_sources(
                api_key, listing, company, cutoff, 2 if body.horizon == "intraday" else 14,
                model=settings.groq_research_search_model or DEFAULT_GROQ_MODEL,
            )
    news = SourceResult(status="partial", items=discovered.news) if discovered.news else _news(request, body, cutoff)
    news_coverage = news.status
    if isinstance(model, GroqSignalModel) and news_coverage in {"not_configured", "not_permitted"}:
        news_coverage = "rate_limited" if discovered.status == "rate_limited" else "unavailable"
    report = ResearchReport(
        as_of=cutoff, last_bar=technical.snapshot.last_candle_at, explanation="Analysis unavailable.",
        search_retry_at=discovered.retry_at,
        news_coverage=news_coverage, market_coverage=market.status if market else "unavailable",
        fundamentals_coverage=(
            "available" if discovered.fundamentals else
            "rate_limited" if discovered.status == "rate_limited" else "unavailable"
        ),
        fundamentals=list(discovered.fundamentals),
    )
    evidence = {}
    if technical.status == "ready":
        for field in ("close", "sma", "ema", "rsi", "atr", "adx", "relative_volume", "prior_range_high", "prior_range_low"):
            value = getattr(technical.snapshot, field)
            if value is not None:
                evidence[field] = str(value)
        if market:
            evidence.update({metric.kind: str(metric.value) for metric in market.metrics})
        for metric in discovered.fundamentals:
            evidence[metric.metric] = f"{metric.value_pct}% for quarter ending {metric.period_end}"
    result = run_research(model, listing, body.horizon, evidence, news.items, report)
    if result.verdict not in {"BUY", "SELL"}:
        return result
    setup, issue = research_levels(
        result.verdict, technical.snapshot, provider.equity_tick_size(body.exchange, body.symbol),
        cutoff, datetime.now(timezone.utc), body.horizon,
    )
    if setup is None:
        return result.model_copy(update={
            "verdict": "WAIT", "proposed_direction": result.verdict, "trade_setup_issue": issue,
        })
    return result.model_copy(update={"trade_setup": setup})


def _news(request: Request, body: ResearchRequest, cutoff: datetime) -> SourceResult:
    source = getattr(request.app.state, "news_provider", None)
    if source is None:
        return SourceResult(status="not_configured")
    if not request.app.state.research_send_news:
        return SourceResult(status="not_permitted")
    company = _company_name(request, body)
    events = EventRequest(
        exchange=body.exchange, symbol=body.symbol,
        company_name=company,
        cutoff=cutoff, event_from=cutoff - timedelta(days=2 if body.horizon == "intraday" else 14),
    )
    return MarketContextService(news=source).fetch_news(events, live=True)



def _company_name(request: Request, body: ResearchRequest) -> str | None:
    try:
        listings = request.app.state.kite_provider.search_instruments(body.symbol, body.exchange, limit=1)
    except KiteProviderError:
        return None
    return listings[0].name if listings and listings[0].symbol == body.symbol else None
