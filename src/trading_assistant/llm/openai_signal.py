from trading_assistant.llm.hosted_signal import HostedSignalModel, assessment_format

DEFAULT_OPENAI_MODEL = "gpt-5.4-mini-2026-03-17"


class OpenAISignalModel(HostedSignalModel):
    endpoint = "https://api.openai.com/v1/responses"

    def __init__(self, api_key: str, model: str = DEFAULT_OPENAI_MODEL) -> None:
        super().__init__(api_key, model)

    def request_body(self, payload: str, instructions: str, schema: dict, output_tokens: int) -> dict:
        return {
            "model": self._model, "instructions": instructions, "input": payload,
            "store": False, "max_output_tokens": output_tokens,
            "text": {"format": {"type": "json_schema", **assessment_format(schema)}},
        }

    def response_text(self, data: dict) -> str | None:
        if data.get("status") != "completed":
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
        return text[0] if len(text) == 1 else None
