from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


BACKEND_DIR = Path(__file__).resolve().parents[3]

MEDIA_ENV_FILE = BACKEND_DIR / ".env.media"


class MediaConfigurationError(ValueError):
    """Raised when media storage configuration is invalid."""


class MediaSettings(BaseSettings):

    MEDIA_STORAGE_BACKEND: Literal["local"] = "local"

    MEDIA_ROOT: Path = Field(
        default=Path("var/media"),
    )

    model_config = SettingsConfigDict(
        env_file=MEDIA_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("MEDIA_ROOT", mode="before")
    @classmethod
    def validate_media_root(cls, value):

        if isinstance(value, str) and not value.strip():

            raise ValueError(
                "Media root cannot be empty."
            )

        return value


def get_media_settings() -> MediaSettings:
    """Load media configuration when required."""

    return MediaSettings()


def resolve_media_root(
    settings: MediaSettings | None = None,
) -> Path:
    """
    Resolve the configured private media directory.

    Relative paths are resolved against the backend
    directory, not the current working directory.

    This function does not create directories.
    """

    if settings is None:

        settings = get_media_settings()

    configured_root = settings.MEDIA_ROOT

    if not configured_root.is_absolute():

        configured_root = (
            BACKEND_DIR / configured_root
        )

    root = configured_root.resolve()

    backend_root = BACKEND_DIR.resolve()

    if root == backend_root:

        raise MediaConfigurationError(
            "Media root cannot be the backend directory."
        )

    if root in backend_root.parents:

        raise MediaConfigurationError(
            "Media root cannot contain the backend directory."
        )

    protected_directories = (
        backend_root / "app",
        backend_root / "migrations",
        backend_root / "venv",
        backend_root.parent / "src",
        backend_root.parent / "assets",
        backend_root.parent / "public",
        backend_root.parent / ".git",
        backend_root / "static",
        backend_root / "public",
        backend_root / ".git",
    )

    for directory in protected_directories:

        protected = directory.resolve()

        if (
            root == protected
            or protected in root.parents
            or root in protected.parents
        ):

            raise MediaConfigurationError(
                "Media root overlaps a protected directory."
            )

    if root.exists() and not root.is_dir():

        raise MediaConfigurationError(
            "Media root must be a directory."
        )

    return root