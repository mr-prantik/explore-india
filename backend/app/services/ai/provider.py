
from app.services.ai.base import AIProvider
from app.services.ai.config import get_ai_settings
from app.services.ai.gemini_provider import GeminiProvider


def get_ai_provider() -> AIProvider:
    """Create the configured AI provider."""

    settings = get_ai_settings()

    if not settings.GEMINI_MODEL.strip():
        raise ValueError(
            "Gemini model has not been configured."
        )

    return GeminiProvider(
        api_key=(
            settings.GEMINI_API_KEY.get_secret_value()
        ),
        model_name=settings.GEMINI_MODEL,
    )
