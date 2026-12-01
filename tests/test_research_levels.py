from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from trading_assistant.api import research
from trading_assistant.llm.openai_signal import OpenAISignalModel

BAR = datetime.fromisoformat("2026-12-01T11:00:00+05:30")


@pytest.mark.parametrize(("direction", "minutes", "expected"), [
    ("BUY", 17, "BUY"), ("SELL", 17, "SELL"), ("BUY", 32, "WAIT"), ("WAIT", 17, "WAIT"),
])
def test_research_api_pairs_directional_verdicts_with_validated_levels(monkeypatch, direction, minutes, expected):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return (BAR + timedelta(minutes=minutes)).astimezone(tz)

    snapshot = SimpleNamespace(
        last_candle_at=BAR, close=Decimal("100"), high=Decimal("101"),
        low=Decimal("99"), atr=Decimal("3"), sma=None, ema=None, rsi=Decimal("55"),
        adx=None, relative_volume=None, prior_range_high=None, prior_range_low=None,
    )
    monkeypatch.setattr(research, "datetime", Clock)
    monkeypatch.setattr(research, "build_technical_evidence", lambda *args: SimpleNamespace(status="ready", snapshot=snapshot))
    monkeypatch.setattr(research, "comparison_window", lambda *args: None)
    monkeypatch.setattr(OpenAISignalModel, "complete", lambda *args: (
        f'{{"verdict":"{direction}","explanation":"Test case.","evidence_ids":["rsi"]}}'
    ))
    app = FastAPI()
    app.include_router(research.router)
    app.state.signal_model = OpenAISignalModel("unused")
    app.state.kite_provider = SimpleNamespace(
        candles=lambda **kwargs: None, equity_tick_size=lambda *args: Decimal("0.05"),
    )

    with TestClient(app) as client:
        result = client.post("/api/v1/research", json={"exchange": "NSE", "symbol": "AWL", "horizon": "intraday"})
    assert result.status_code == 200
    data = result.json()
    assert data["verdict"] == expected
    if expected == "WAIT":
        assert data["trade_setup"] is None
        if direction == "BUY":
            assert data["proposed_direction"] == "BUY"
            assert "too old" in data["trade_setup_issue"]
        return

    levels = data["trade_setup"]
    entry, limit, target, stop = map(Decimal, (levels["entry_trigger"], levels["entry_limit"], levels["target"], levels["stop"]))
    if expected == "BUY":
        assert stop < entry <= limit < target
    else:
        assert target < limit <= entry < stop
    assert Decimal(levels["net_reward_to_risk"]) >= Decimal("1.5")
