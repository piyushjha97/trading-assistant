import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from trading_assistant.config import Settings
from trading_assistant.llm.groq_signal import GroqSignalModel
from trading_assistant.llm.openai_signal import OpenAISignalModel
from trading_assistant.llm.providers import configured_signal_model
from trading_assistant.llm.signal import NoOpSignalModel, SignalInput, SignalModelUnavailable

INPUT = SignalInput("fixture", "SELL", {
    "benchmark_return": Decimal("-0.52"), "portfolio_value": Decimal("900"),
})
ASSESSMENT = {"candidate_id": "fixture", "decision": "ABSTAIN", "evidence_ids": ["benchmark_return"]}


def mock_completion(*, assessment: dict = ASSESSMENT, finish_reason: str = "stop", refusal: str | None = None):
    return SimpleNamespace(status_code=200, json=lambda: {"choices": [{
        "finish_reason": finish_reason,
        "message": {"content": json.dumps(assessment), "refusal": refusal},
    }]})


def test_groq_serializes_the_shared_contract_and_model_override():
    settings = Settings(
        _env_file=None, kite_api_key="unused", signal_model_provider="groq",
        groq_api_key="test-key", groq_signal_model="openai/gpt-oss-120b",
    )
    model = configured_signal_model(settings)
    assert isinstance(model, GroqSignalModel)
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=mock_completion()) as post:
        result = model.assess(INPUT)
    assert result and result.decision == "ABSTAIN"
    assert post.call_args.args == ("https://api.groq.com/openai/v1/chat/completions",)
    request = post.call_args.kwargs
    assert request["headers"] == {"Authorization": "Bearer test-key"}
    assert request["allow_redirects"] is False
    body = request["json"]
    assert body["model"] == "openai/gpt-oss-120b"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert json.loads(body["messages"][1]["content"]) == {
        "candidate_id": "fixture", "direction": "SELL", "evidence": {"benchmark_return": "-0.52"},
    }


@pytest.mark.parametrize("response", [
    mock_completion(finish_reason="length"),
    mock_completion(refusal="Declined"),
    mock_completion(assessment={**ASSESSMENT, "target": 123}),
])
def test_groq_rejects_unusable_completions(response):
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=response):
        assert GroqSignalModel("test-key").assess(INPUT) is None


def test_groq_rate_limit_returns_without_retry():
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=SimpleNamespace(status_code=429)) as post:
        with pytest.raises(SignalModelUnavailable, match="model_rate_limited"):
            GroqSignalModel("test-key").assess(INPUT)
    post.assert_called_once()


@pytest.mark.parametrize(("provider", "expected"), [
    ("noop", NoOpSignalModel), ("openai", OpenAISignalModel), ("groq", GroqSignalModel),
])
def test_provider_is_selected_without_an_http_call(provider, expected):
    with patch("trading_assistant.llm.hosted_signal.requests.post") as post:
        assert isinstance(configured_signal_model(Settings(_env_file=None, kite_api_key="unused", signal_model_provider=provider)), expected)
    post.assert_not_called()
