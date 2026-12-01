from trading_assistant.llm.hosted_signal import SIGNAL_INSTRUCTIONS, HostedSignalModel, assessment_format

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


class GroqSignalModel(HostedSignalModel):
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str, model: str = DEFAULT_GROQ_MODEL) -> None:
        super().__init__(api_key, model)

    def request_body(self, payload: str) -> dict:
        format = assessment_format()
        # Keep the provider schema portable and enforce the item limit in Python.
        format["schema"]["properties"]["evidence_ids"].pop("maxItems", None)
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SIGNAL_INSTRUCTIONS},
                {"role": "user", "content": payload},
            ],
            "max_completion_tokens": 512,
            "reasoning_effort": "low",
            "response_format": {"type": "json_schema", "json_schema": format},
        }

    def response_text(self, data: dict) -> str | None:
        choices = data.get("choices")
        if not isinstance(choices, list) or len(choices) != 1:
            return None
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            return None
        message = choice.get("message")
        if not isinstance(message, dict) or message.get("refusal"):
            return None
        content = message.get("content")
        return content if isinstance(content, str) else None
