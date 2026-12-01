import json
from concurrent.futures import Future
from threading import Lock

import requests
from pydantic import ValidationError

from trading_assistant.llm.signal import SignalAssessment, SignalInput, SignalModelUnavailable

DEFAULT_OPENAI_MODEL = "gpt-5.4-mini-2026-03-17"
_ENDPOINT = "https://api.openai.com/v1/responses"
_EVIDENCE_FIELDS = {
    "close", "ema", "atr", "relative_volume", "prior_range_high", "prior_range_low",
    "benchmark_return", "sector_return",
}
_INSTRUCTIONS = """Assess one hypothetical intraday paper-trade setup that already passed baseline rules.
Use only the supplied numeric evidence. Benchmark and sector returns are percentages.
APPROVE only when the evidence supports the candidate direction without a material conflict.
Otherwise ABSTAIN, including when there is insufficient evidence to decide.
Copy the candidate ID exactly. Cite one to eight supplied evidence keys that support your decision.
Do not generate prices, change the direction, or use outside facts. Return the required object only."""


class OpenAISignalModel:
    """Assess a prevalidated paper candidate through the OpenAI Responses API."""

    def __init__(self, api_key: str, model: str = DEFAULT_OPENAI_MODEL) -> None:
        self._api_key = api_key
        self._model = model
        self._lock = Lock()
        self._in_flight: dict[str, Future[SignalAssessment | None]] = {}

    def assess(self, evidence: SignalInput) -> SignalAssessment | None:
        if not self._api_key:
            raise SignalModelUnavailable("model_key_missing")
        payload = json.dumps({
            "candidate_id": evidence.candidate_id, "direction": evidence.direction,
            "evidence": {
                name: str(value) for name, value in evidence.evidence.items()
                if name in _EVIDENCE_FIELDS and value.is_finite()
            },
        }, sort_keys=True)
        with self._lock:
            existing = self._in_flight.get(payload)
            if existing is None:
                pending: Future[SignalAssessment | None] = Future()
                self._in_flight[payload] = pending
        if existing is not None:
            return existing.result(timeout=11)

        try:
            assessment = self._request(payload)
            pending.set_result(assessment)
            return assessment
        except Exception as error:
            pending.set_exception(error)
            raise
        finally:
            with self._lock:
                self._in_flight.pop(payload, None)

    def _request(self, payload: str) -> SignalAssessment | None:
        try:
            response = requests.post(
                _ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model, "instructions": _INSTRUCTIONS, "input": payload,
                    "store": False, "max_output_tokens": 256,
                    "text": {"format": {
                        "type": "json_schema", "name": "signal_assessment", "strict": True,
                        "schema": SignalAssessment.model_json_schema(),
                    }},
                },
                timeout=(2, 8),
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise SignalModelUnavailable("model_rate_limited" if response.status_code == 429 else "model_unavailable")
            data = response.json()
        except requests.Timeout:
            raise SignalModelUnavailable("model_timeout") from None
        except (requests.RequestException, ValueError):
            raise SignalModelUnavailable("model_unavailable") from None

        if not isinstance(data, dict) or data.get("status") != "completed":
            return None
        output = data.get("output")
        if not isinstance(output, list):
            return None
        text = []
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            content = item.get("content")
            if not isinstance(content, list):
                return None
            for part in content:
                if not isinstance(part, dict) or part.get("type") == "refusal":
                    return None
                if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    text.append(part["text"])
        if len(text) != 1:
            return None
        try:
            return SignalAssessment.model_validate_json(text[0])
        except ValidationError:
            return None
