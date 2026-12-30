from pathlib import Path

from pydantic import SecretStr

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


BACKEND_DIR = Path(__file__).resolve().parents[3]

AI_ENV_FILE = BACKEND_DIR / ".env.ai"


class AISettings(BaseSettings):

    GEMINI_API_KEY: SecretStr

    # Text generation model
    GEMINI_MODEL: str = ""

    # Illustration generation model
    GEMINI_IMAGE_MODEL: str = ""

    model_config = SettingsConfigDict(
        env_file=AI_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


def get_ai_settings() -> AISettings:
    """Load AI configuration when required."""

    settings = AISettings()

    if not settings.GEMINI_API_KEY.get_secret_value().strip():

        raise ValueError(
            "Gemini API key cannot be empty."
        )

    return settings