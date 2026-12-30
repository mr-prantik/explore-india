import unittest
import uuid

from datetime import datetime, timezone

from app.services.ai.illustration_base import (
    IllustrationProvider,
    IllustrationProviderRequest,
    IllustrationProviderResult,
    IllustrationProviderError,
    IllustrationProviderValidationError,
)

from app.services.illustration_prompt import (
    IllustrationPromptResult,
    MAX_PROMPT_CHARACTERS,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
    TARGET_ASPECT_RATIO,
)


class FakeIllustrationProvider(
    IllustrationProvider
):
    """
    Simulated provider for offline interface tests.

    The returned bytes are deliberately not a real image.
    """

    def __init__(self):

        self.closed = False

        self.last_request = None

    def generate_illustration(
        self,
        request: IllustrationProviderRequest,
    ) -> IllustrationProviderResult:

        if not isinstance(
            request,
            IllustrationProviderRequest,
        ):

            raise IllustrationProviderValidationError(
                "Valid illustration request required."
            )

        self.last_request = request

        return IllustrationProviderResult(

            image_bytes=b"simulated-image-bytes",

            content_type="image/png",

            provider_name="test-provider",

            model_name="test-image-model",

            generated_at=datetime.now(
                timezone.utc
            ),
        )

    def close(self):

        self.closed = True


class FailingIllustrationProvider(
    IllustrationProvider
):

    def generate_illustration(
        self,
        request,
    ):

        raise IllustrationProviderError(
            "Simulated provider failure."
        )


class TestIllustrationProvider(unittest.TestCase):

    def valid_request(self):

        return IllustrationProviderRequest(
            prompt=(
                "A friendly magical train "
                "travelling through Rajasthan."
            )
        )

    def valid_result_data(self):

        return {

            "image_bytes": b"simulated-image-bytes",

            "content_type": "image/png",

            "provider_name": "test-provider",

            "model_name": "test-image-model",

            "generated_at": datetime.now(
                timezone.utc
            ),
        }

    # -------------------------------------------------
    # Request validation
    # -------------------------------------------------

    def test_valid_request(self):

        request = self.valid_request()

        self.assertEqual(
            request.target_width,
            TARGET_IMAGE_WIDTH,
        )

        self.assertEqual(
            request.target_height,
            TARGET_IMAGE_HEIGHT,
        )

        self.assertEqual(
            request.aspect_ratio,
            TARGET_ASPECT_RATIO,
        )

    def test_empty_prompt_blocked(self):

        for value in ("", "   ", None):

            with self.subTest(value=value):

                with self.assertRaises(
                    IllustrationProviderValidationError
                ):

                    IllustrationProviderRequest(
                        prompt=value
                    )

    def test_oversized_prompt_blocked(self):

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderRequest(
                prompt="x" * (
                    MAX_PROMPT_CHARACTERS + 1
                )
            )

    def test_invalid_target_width(self):

        for width in (
            0,
            2048,
            "1024",
            True,
        ):

            with self.subTest(width=width):

                with self.assertRaises(
                    IllustrationProviderValidationError
                ):

                    IllustrationProviderRequest(
                        prompt="Test illustration.",
                        target_width=width,
                    )

    def test_invalid_target_height(self):

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderRequest(
                prompt="Test illustration.",
                target_height=0,
            )

    def test_invalid_aspect_ratio(self):

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderRequest(
                prompt="Test illustration.",
                aspect_ratio="16:9",
            )

    def test_request_from_prompt_result(self):

        prompt_result = IllustrationPromptResult(

            story_page_id=uuid.uuid4(),

            prompt="Trusted illustration prompt.",

            page_context_fingerprint="a" * 64,

            config_version=1,

            prompt_builder_version=1,

            target_width=TARGET_IMAGE_WIDTH,

            target_height=TARGET_IMAGE_HEIGHT,

            aspect_ratio=TARGET_ASPECT_RATIO,
        )

        request = (
            IllustrationProviderRequest
            .from_prompt_result(
                prompt_result
            )
        )

        self.assertEqual(
            request.prompt,
            prompt_result.prompt,
        )

    def test_invalid_prompt_result_blocked(self):

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderRequest.from_prompt_result(
                {"prompt": "Invalid object"}
            )

    # -------------------------------------------------
    # Result validation
    # -------------------------------------------------

    def test_valid_provider_result(self):

        data = self.valid_result_data()

        result = IllustrationProviderResult(
            **data
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

        self.assertEqual(
            result.size_bytes,
            len(data["image_bytes"]),
        )

    def test_empty_image_blocked(self):

        data = self.valid_result_data()

        data["image_bytes"] = b""

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderResult(
                **data
            )

    def test_non_bytes_image_blocked(self):

        data = self.valid_result_data()

        data["image_bytes"] = "invalid-data"

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderResult(
                **data
            )

    def test_oversized_image_blocked(self):

        data = self.valid_result_data()

        data["image_bytes"] = b"x" * (
            MAX_IMAGE_BYTES + 1
        )

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderResult(
                **data
            )

    def test_unsupported_content_type(self):

        data = self.valid_result_data()

        data["content_type"] = "image/svg+xml"

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderResult(
                **data
            )

    def test_invalid_provider_metadata(self):

        cases = [

            ("provider_name", ""),

            ("provider_name", "   "),

            ("provider_name", "x" * 101),

            ("model_name", None),

            ("model_name", "x" * 201),

            ("model_name", " leading-space"),
        ]

        for field_name, value in cases:

            with self.subTest(
                field=field_name,
                value=value,
            ):

                data = self.valid_result_data()

                data[field_name] = value

                with self.assertRaises(
                    IllustrationProviderValidationError
                ):

                    IllustrationProviderResult(
                        **data
                    )

    def test_naive_timestamp_blocked(self):

        data = self.valid_result_data()

        data["generated_at"] = datetime.now()

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            IllustrationProviderResult(
                **data
            )

    # -------------------------------------------------
    # Provider behavior
    # -------------------------------------------------

    def test_fake_provider_generation(self):

        provider = FakeIllustrationProvider()

        request = self.valid_request()

        result = provider.generate_illustration(
            request
        )

        self.assertIsInstance(
            result,
            IllustrationProviderResult,
        )

        self.assertEqual(
            provider.last_request,
            request,
        )

        self.assertEqual(
            result.provider_name,
            "test-provider",
        )

    def test_abstract_provider_cannot_be_instantiated(self):

        with self.assertRaises(TypeError):

            IllustrationProvider()

    def test_provider_context_manager_closes_resources(self):

        with FakeIllustrationProvider() as provider:

            provider.generate_illustration(
                self.valid_request()
            )

            self.assertFalse(
                provider.closed
            )

        self.assertTrue(
            provider.closed
        )

    def test_provider_error_propagates(self):

        provider = FailingIllustrationProvider()

        with self.assertRaises(
            IllustrationProviderError
        ):

            provider.generate_illustration(
                self.valid_request()
            )

    def test_sensitive_payloads_excluded_from_repr(self):

        request = IllustrationProviderRequest(
            prompt="Internal generation prompt"
        )

        result = IllustrationProviderResult(
            **self.valid_result_data()
        )

        self.assertNotIn(
            "Internal generation prompt",
            repr(request),
        )

        self.assertNotIn(
            "simulated-image-bytes",
            repr(result),
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)