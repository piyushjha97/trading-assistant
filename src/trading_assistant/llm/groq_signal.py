from trading_assistant.llm.hosted_signal import HostedSignalModel, assessment_format

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


class GroqSignalModel(HostedSignalModel):
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str, model: str = DEFAULT_GROQ_MODEL) -> None:
        super().__init__(api_key, model)

    def request_body(self, payload: str, instructions: str, schema: dict, output_tokens: int) -> dict:
        format = assessment_format(schema)
        # Keep the provider schema portable and enforce the item limit in Python.
        for field in format["schema"]["properties"].values():
            field.pop("maxItems", None)
            field.pop("minItems", None)
            field.pop("maxLength", None)
            field.pop("minLength", None)
        for definition in format["schema"].get("$defs", {}).values():
            for field in definition.get("properties", {}).values():
                field.pop("minimum", None)
                field.pop("maximum", None)
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": payload},
            ],
            "max_completion_tokens": output_tokens,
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
