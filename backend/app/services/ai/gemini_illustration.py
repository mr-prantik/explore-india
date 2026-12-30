from datetime import datetime, timezone

from google import genai
from google.genai import types

from app.services.ai.illustration_base import (
    IllustrationProvider,
    IllustrationProviderRequest,
    IllustrationProviderResult,
    IllustrationProviderError,
    IllustrationProviderValidationError,
    IllustrationProviderConfigurationError,
)


GEMINI_IMAGE_PROVIDER_NAME = "gemini"

GEMINI_IMAGE_REQUEST_TIMEOUT_MS = 120_000


class GeminiIllustrationProvider(
    IllustrationProvider
):
    """
    Generate candidate storybook illustrations
    using Google's Gemini image generation models.

    This provider does not approve, attach,
    publish or persist images.
    """

    def __init__(
        self,
        api_key: str,
        model_name: str,
    ):

        if (
            not isinstance(api_key, str)
            or not api_key.strip()
        ):

            raise IllustrationProviderConfigurationError(
                "Gemini API key is required."
            )

        if (
            not isinstance(model_name, str)
            or not model_name.strip()
        ):

            raise IllustrationProviderConfigurationError(
                "Gemini image model is required."
            )

        if len(model_name.strip()) > 200:

            raise IllustrationProviderConfigurationError(
                "Gemini image model name is too long."
            )

        self.model_name = model_name.strip()

        self.client = genai.Client(

            api_key=api_key.strip(),

            http_options=types.HttpOptions(

                timeout=(
                    GEMINI_IMAGE_REQUEST_TIMEOUT_MS
                ),

            ),
        )

        self._closed = False

    def generate_illustration(
        self,
        request: IllustrationProviderRequest,
    ) -> IllustrationProviderResult:

        if not isinstance(
            request,
            IllustrationProviderRequest,
        ):

            raise IllustrationProviderValidationError(
                "Valid illustration generation "
                "request required."
            )

        if self._closed:

            raise IllustrationProviderError(
                "Illustration provider is closed."
            )

        try:

            response = (
                self.client.models.generate_content(

                    model=self.model_name,

                    contents=request.prompt,

                    config=types.GenerateContentConfig(

                        response_modalities=[
                            "IMAGE"
                        ],

                        image_config=types.ImageConfig(

                            aspect_ratio=(
                                request.aspect_ratio
                            ),

                        ),

                    ),

                )
            )

            return self.extract_image_result(
                response
            )

        except IllustrationProviderError:

            raise

        except IllustrationProviderValidationError:

            raise IllustrationProviderError(
                "Gemini returned invalid illustration data."
            ) from None

        except Exception:

            raise IllustrationProviderError(
                "Gemini illustration generation "
                "request failed."
            ) from None

    def extract_image_result(
        self,
        response,
    ) -> IllustrationProviderResult:

        if response is None:

            raise IllustrationProviderError(
                "Gemini returned an empty response."
            )

        # Reject responses blocked at prompt level.

        prompt_feedback = getattr(
            response,
            "prompt_feedback",
            None,
        )

        block_reason = getattr(
            prompt_feedback,
            "block_reason",
            None,
        )

        if block_reason is not None:

            reason = getattr(
                block_reason,
                "value",
                block_reason,
            )

            if reason not in (
                "",
                "BLOCK_REASON_UNSPECIFIED",
            ):

                raise IllustrationProviderError(
                    "Gemini blocked the illustration request."
                )

        candidates = getattr(
            response,
            "candidates",
            None,
        )

        if not candidates:

            raise IllustrationProviderError(
                "Gemini returned no illustration candidates."
            )

        if len(candidates) != 1:

            raise IllustrationProviderError(
                "Gemini must return exactly "
                "one illustration candidate."
            )

        candidate = candidates[0]

        finish_reason = getattr(
            candidate,
            "finish_reason",
            None,
        )

        finish_reason_value = getattr(
            finish_reason,
            "value",
            finish_reason,
        )

        if finish_reason_value != "STOP":

            raise IllustrationProviderError(
                "Gemini did not complete "
                "illustration generation successfully."
            )

        content = getattr(
            candidate,
            "content",
            None,
        )

        parts = getattr(
            content,
            "parts",
            None,
        )

        if not parts:

            raise IllustrationProviderError(
                "Gemini returned no image content."
            )

        image_parts = []

        for part in parts:

            # Ignore intermediate reasoning parts.

            if getattr(part, "thought", False):

                continue

            inline_data = getattr(
                part,
                "inline_data",
                None,
            )

            if inline_data is not None:

                image_parts.append(
                    inline_data
                )

        if len(image_parts) == 0:

            raise IllustrationProviderError(
                "Gemini returned no generated image."
            )

        if len(image_parts) != 1:

            raise IllustrationProviderError(
                "Gemini returned multiple generated images."
            )

        image = image_parts[0]

        return IllustrationProviderResult(

            image_bytes=getattr(
                image,
                "data",
                None,
            ),

            content_type=getattr(
                image,
                "mime_type",
                None,
            ),

            provider_name=(
                GEMINI_IMAGE_PROVIDER_NAME
            ),

            model_name=self.model_name,

            generated_at=datetime.now(
                timezone.utc
            ),
        )

    def close(self) -> None:
        """Release resources held by the Gemini client."""

        if self._closed:

            return

        self.client.close()

        self._closed = True