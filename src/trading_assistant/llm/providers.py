from trading_assistant.config import Settings
from trading_assistant.llm.groq_signal import DEFAULT_GROQ_MODEL, GroqSignalModel
from trading_assistant.llm.openai_signal import DEFAULT_OPENAI_MODEL, OpenAISignalModel
from trading_assistant.llm.signal import NoOpSignalModel, SignalModel


def configured_signal_model(settings: Settings) -> SignalModel:
    match settings.signal_model_provider:
        case "groq":
            return GroqSignalModel(
                settings.groq_api_key.get_secret_value(), settings.groq_signal_model or DEFAULT_GROQ_MODEL,
            )
        case "openai":
            return OpenAISignalModel(
                settings.openai_api_key.get_secret_value(), settings.openai_signal_model or DEFAULT_OPENAI_MODEL,
            )
        case "noop":
            return NoOpSignalModel()
