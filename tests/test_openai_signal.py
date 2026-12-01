import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests

from trading_assistant.llm.openai_signal import OpenAISignalModel
from trading_assistant.llm.signal import SignalInput, SignalModelUnavailable

INPUT = SignalInput("fixture", "BUY", {"close": Decimal("105.20"), "portfolio_value": Decimal("900")})


def _response(*parts, status="completed"):
    return SimpleNamespace(status_code=200, json=lambda: {
        "status": status, "output": [
            {"type": "reasoning"},
            {"type": "message", "content": list(parts)},
        ],
    })


def test_structured_request_and_projection():
    part = {"type": "output_text", "text": '{"candidate_id":"fixture","decision":"APPROVE","evidence_ids":["close"]}'}
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=_response(part)) as post:
        result = OpenAISignalModel("fixture-key").assess(INPUT)
    assert result and result.evidence_ids == ("close",)
    args, kwargs = post.call_args
    assert args == ("https://api.openai.com/v1/responses",)
    assert kwargs["allow_redirects"] is False
    assert kwargs["json"]["store"] is False
    assert kwargs["json"]["text"]["format"]["strict"] is True
    assert json.loads(kwargs["json"]["input"])["evidence"] == {"close": "105.20"}


@pytest.mark.parametrize("response", [
    _response({"type": "refusal", "refusal": "Declined"}),
    _response(status="incomplete"),
    _response({"type": "output_text", "text": "{}"}),
])
def test_unusable_response_does_not_approve(response):
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=response):
        assert OpenAISignalModel("fixture-key").assess(INPUT) is None


@pytest.mark.parametrize(("response", "error", "reason"), [
    (SimpleNamespace(status_code=429), None, "model_rate_limited"),
    (None, requests.Timeout(), "model_timeout"),
])
def test_provider_errors_are_classified_without_retries(response, error, reason):
    with patch("trading_assistant.llm.hosted_signal.requests.post", return_value=response, side_effect=error) as post:
        with pytest.raises(SignalModelUnavailable, match=reason):
            OpenAISignalModel("fixture-key").assess(INPUT)
    post.assert_called_once()


def test_missing_key_makes_no_request():
    with patch("trading_assistant.llm.hosted_signal.requests.post") as post:
        with pytest.raises(SignalModelUnavailable, match="model_key_missing"):
            OpenAISignalModel("").assess(INPUT)
    post.assert_not_called()
