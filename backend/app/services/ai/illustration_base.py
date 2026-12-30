from abc import ABC, abstractmethod

from dataclasses import dataclass, field

from datetime import datetime

from app.services.illustration_prompt import (
    IllustrationPromptResult,
    MAX_PROMPT_CHARACTERS,
)

from app.services.storybook_illustration_config import (
    ALLOWED_IMAGE_CONTENT_TYPES,
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
    TARGET_ASPECT_RATIO,
)


class IllustrationProviderError(RuntimeError):
    """Raised when illustration generation fails."""


class IllustrationProviderConfigurationError(ValueError):
    """Raised when provider configuration is invalid."""


class IllustrationProviderValidationError(ValueError):
    """Raised when provider request or result is invalid."""


@dataclass(frozen=True)
class IllustrationProviderRequest:
    """
    Provider-independent illustration generation request.

    Construct this request using the trusted
    illustration prompt builder.
    """

    prompt: str = field(repr=False)

    target_width: int = TARGET_IMAGE_WIDTH

    target_height: int = TARGET_IMAGE_HEIGHT

    aspect_ratio: str = TARGET_ASPECT_RATIO

    def __post_init__(self):

        if not isinstance(self.prompt, str):

            raise IllustrationProviderValidationError(
                "Illustration prompt must be a string."
            )

        if not self.prompt.strip():

            raise IllustrationProviderValidationError(
                "Illustration prompt cannot be empty."
            )

        if len(self.prompt) > MAX_PROMPT_CHARACTERS:

            raise IllustrationProviderValidationError(
                "Illustration prompt exceeds "
                "maximum permitted length."
            )

        if (
            type(self.target_width) is not int
            or self.target_width != TARGET_IMAGE_WIDTH
        ):

            raise IllustrationProviderValidationError(
                "Unsupported target image width."
            )

        if (
            type(self.target_height) is not int
            or self.target_height != TARGET_IMAGE_HEIGHT
        ):

            raise IllustrationProviderValidationError(
                "Unsupported target image height."
            )

        if self.aspect_ratio != TARGET_ASPECT_RATIO:

            raise IllustrationProviderValidationError(
                "Unsupported illustration aspect ratio."
            )

    @classmethod
    def from_prompt_result(
        cls,
        result: IllustrationPromptResult,
    ) -> "IllustrationProviderRequest":

        if not isinstance(
            result,
            IllustrationPromptResult,
        ):

            raise IllustrationProviderValidationError(
                "Valid illustration prompt result required."
            )

        return cls(

            prompt=result.prompt,

            target_width=result.target_width,

            target_height=result.target_height,

            aspect_ratio=result.aspect_ratio,
        )


@dataclass(frozen=True)
class IllustrationProviderResult:
    """
    Unverified image candidate returned by a provider.

    Image bytes must undergo independent decoding,
    validation and normalization before storage.
    """

    image_bytes: bytes = field(repr=False)

    content_type: str

    provider_name: str

    model_name: str

    generated_at: datetime

    def __post_init__(self):

        if not isinstance(
            self.image_bytes,
            bytes,
        ):

            raise IllustrationProviderValidationError(
                "Generated image must contain bytes."
            )

        if not self.image_bytes:

            raise IllustrationProviderValidationError(
                "Generated image is empty."
            )

        if len(self.image_bytes) > MAX_IMAGE_BYTES:

            raise IllustrationProviderValidationError(
                "Generated image exceeds "
                "maximum permitted size."
            )

        if (
            not isinstance(self.content_type, str)
            or self.content_type
            not in ALLOWED_IMAGE_CONTENT_TYPES
        ):

            raise IllustrationProviderValidationError(
                "Unsupported generated image content type."
            )

        self.validate_provider_metadata(
            self.provider_name,
            "Provider name",
            100,
        )

        self.validate_provider_metadata(
            self.model_name,
            "Model name",
            200,
        )

        if not isinstance(
            self.generated_at,
            datetime,
        ):

            raise IllustrationProviderValidationError(
                "Generation timestamp must be a datetime."
            )

        if (
            self.generated_at.tzinfo is None
            or self.generated_at.utcoffset() is None
        ):

            raise IllustrationProviderValidationError(
                "Generation timestamp must include "
                "timezone information."
            )

    @staticmethod
    def validate_provider_metadata(
        value,
        field_name: str,
        max_length: int,
    ):

        if not isinstance(value, str):

            raise IllustrationProviderValidationError(
                f"{field_name} must be a string."
            )

        if not value.strip():

            raise IllustrationProviderValidationError(
                f"{field_name} cannot be empty."
            )

        if value != value.strip():

            raise IllustrationProviderValidationError(
                f"{field_name} must not contain "
                "leading or trailing whitespace."
            )

        if len(value) > max_length:

            raise IllustrationProviderValidationError(
                f"{field_name} exceeds "
                "maximum permitted length."
            )

    @property
    def size_bytes(self) -> int:
        """Return the unnormalized image byte size."""

        return len(
            self.image_bytes
        )


class IllustrationProvider(ABC):
    """
    Common interface for Explore India
    AI illustration generation providers.
    """

    @abstractmethod
    def generate_illustration(
        self,
        request: IllustrationProviderRequest,
    ) -> IllustrationProviderResult:
        """
        Generate exactly one candidate illustration.

        Implementations must not approve, attach,
        publish or persist illustrations.
        """

        raise NotImplementedError

    def close(self) -> None:
        """
        Release provider resources.

        Providers that maintain network clients
        should override this method.
        """

        pass

    def __enter__(self):

        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):

        self.close()

        return False