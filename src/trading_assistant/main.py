from contextlib import asynccontextmanager
from pathlib import Path
from collections.abc import AsyncIterator
from hmac import compare_digest
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from trading_assistant.api.instruments import router as instruments_router
from trading_assistant.api.market_context import router as market_context_router
from trading_assistant.api.research import router as research_router
from trading_assistant.api.routes import router
from trading_assistant.api.signals import router as signals_router
from trading_assistant.api.technical import router as technical_router
from trading_assistant.config import get_settings
from trading_assistant.llm.providers import configured_signal_model
from trading_assistant.paper_trading import JsonPaperTradeStore, PaperTradeTracker
from trading_assistant.market_context.news.hypeless import HypelessNewsProvider
from trading_assistant.market_context.news.marketaux import MarketauxNewsProvider
from trading_assistant.market_data.kite_provider import (
    KiteMarketDataProvider,
    KiteProviderError,
)
from trading_assistant.market_data.kite_session import restore_kite_session


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.kite_provider = KiteMarketDataProvider(restore_kite_session(settings))
    app.state.news_provider = None
    if settings.news_provider == "hypeless":
        app.state.news_provider = HypelessNewsProvider(settings.hypeless_api_key.get_secret_value())
    elif settings.news_provider == "marketaux" and settings.marketaux_api_token.get_secret_value():
        app.state.news_provider = MarketauxNewsProvider(settings.marketaux_api_token.get_secret_value())
    app.state.kite_session_lock = Lock()
    app.state.signal_model = configured_signal_model(settings)
    app.state.research_send_news = settings.research_send_news
    app.state.paper_tracker = PaperTradeTracker(JsonPaperTradeStore(Path(".cache/paper-trades.json")))
    yield


app = FastAPI(
    title="Trading Assistant API",
    version="0.1.0",
    description="Local backend for real Kite market data. No market data is persisted.",
    lifespan=lifespan,
)


@app.middleware("http")
async def require_trusted_dashboard(request: Request, call_next):
    expected = get_settings().trading_backend_token.get_secret_value()
    path = request.url.path
    if expected and path.startswith("/api/v1/") and path != "/api/v1/health":
        supplied = request.headers.get("x-trading-backend-token", "")
        if not compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
            return JSONResponse(status_code=401, content={"detail": "Unauthorized."})
    return await call_next(request)


app.include_router(router)
app.include_router(instruments_router)
app.include_router(technical_router)
app.include_router(market_context_router)
app.include_router(signals_router)
app.include_router(research_router)


@app.exception_handler(KiteProviderError)
async def provider_error_handler(_: Request, error: KiteProviderError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": {"code": error.code, "message": error.message}},
    )
