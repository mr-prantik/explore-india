from app.services.ai.base import AIProvider

from app.services.ai.config import get_ai_settings

from app.services.ai.gemini_provider import (
    GeminiProvider,
)

from app.services.ai.gemini_storybook import (
    GeminiStorybookProvider,
)

from app.services.ai.illustration_base import (
    IllustrationProvider,
    IllustrationProviderConfigurationError,
)

from app.services.ai.gemini_illustration import (
    GeminiIllustrationProvider,
)


def get_ai_provider() -> AIProvider:
    """Create the configured knowledge extraction provider."""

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


def get_storybook_provider() -> GeminiStorybookProvider:
    """Create the configured storybook generation provider."""

    settings = get_ai_settings()

    if not settings.GEMINI_MODEL.strip():

        raise ValueError(
            "Gemini model has not been configured."
        )

    return GeminiStorybookProvider(

        api_key=(
            settings.GEMINI_API_KEY.get_secret_value()
        ),

        model_name=settings.GEMINI_MODEL,
    )


def get_illustration_provider() -> IllustrationProvider:
    """Create the configured image generation provider."""

    settings = get_ai_settings()

    if not settings.GEMINI_IMAGE_MODEL.strip():

        raise IllustrationProviderConfigurationError(
            "Gemini image generation model "
            "has not been configured."
        )

    return GeminiIllustrationProvider(

        api_key=(
            settings.GEMINI_API_KEY.get_secret_value()
        ),

        model_name=settings.GEMINI_IMAGE_MODEL,
    )