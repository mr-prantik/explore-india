import unittest

from types import SimpleNamespace

from unittest.mock import MagicMock, patch

from pydantic import SecretStr

from app.services.ai.illustration_base import (
    IllustrationProviderRequest,
    IllustrationProviderResult,
    IllustrationProviderError,
    IllustrationProviderValidationError,
    IllustrationProviderConfigurationError,
)

from app.services.ai.gemini_illustration import (
    GeminiIllustrationProvider,
)

from app.services.ai.provider import (
    get_illustration_provider,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
)


MODULE = "app.services.ai.gemini_illustration"


class TestGeminiIllustration(unittest.TestCase):

    def setUp(self):

        self.mock_client = MagicMock()

        self.patcher = patch(
            f"{MODULE}.genai.Client",
            return_value=self.mock_client,
        )

        self.client_constructor = (
            self.patcher.start()
        )

        self.addCleanup(
            self.patcher.stop
        )

        self.provider = GeminiIllustrationProvider(

            api_key="simulated-test-key",

            model_name="test-image-model",
        )

        self.addCleanup(
            self.provider.close
        )

        self.request = IllustrationProviderRequest(

            prompt=(
                "A friendly magical train travelling "
                "through the Rajasthan desert."
            ),

        )

    def image_part(
        self,
        data=b"simulated-image-content",
        content_type="image/png",
        thought=False,
    ):

        return SimpleNamespace(

            thought=thought,

            inline_data=SimpleNamespace(

                data=data,

                mime_type=content_type,

            ),

        )

    def response(
        self,
        parts=None,
        finish_reason="STOP",
        prompt_feedback=None,
    ):

        if parts is None:

            parts = [
                self.image_part()
            ]

        return SimpleNamespace(

            prompt_feedback=prompt_feedback,

            candidates=[

                SimpleNamespace(

                    finish_reason=finish_reason,

                    content=SimpleNamespace(
                        parts=parts
                    ),

                )

            ],

        )

    def test_successful_image_generation(self):

        self.mock_client.models.generate_content.return_value = (
            self.response()
        )

        result = self.provider.generate_illustration(
            self.request
        )

        self.assertIsInstance(
            result,
            IllustrationProviderResult,
        )

        self.assertEqual(
            result.provider_name,
            "gemini",
        )

        self.assertEqual(
            result.model_name,
            "test-image-model",
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    def test_correct_prompt_and_configuration(self):

        self.mock_client.models.generate_content.return_value = (
            self.response()
        )

        self.provider.generate_illustration(
            self.request
        )

        call = (
            self.mock_client.models
            .generate_content.call_args.kwargs
        )

        self.assertEqual(
            call["model"],
            "test-image-model",
        )

        self.assertEqual(
            call["contents"],
            self.request.prompt,
        )

        self.assertEqual(
            call["config"].response_modalities,
            ["IMAGE"],
        )

        self.assertEqual(
            call["config"].image_config.aspect_ratio,
            "4:3",
        )

    def test_missing_api_key(self):

        with self.assertRaises(
            IllustrationProviderConfigurationError
        ):

            GeminiIllustrationProvider(
                api_key="",
                model_name="test-model",
            )

    def test_missing_model_name(self):

        with self.assertRaises(
            IllustrationProviderConfigurationError
        ):

            GeminiIllustrationProvider(
                api_key="test-key",
                model_name="",
            )

    def test_invalid_request_blocked(self):

        with self.assertRaises(
            IllustrationProviderValidationError
        ):

            self.provider.generate_illustration(
                {"prompt": "invalid request"}
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_empty_response(self):

        self.mock_client.models.generate_content.return_value = None

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_missing_candidates(self):

        self.mock_client.models.generate_content.return_value = (
            SimpleNamespace(
                candidates=[]
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_multiple_candidates_blocked(self):

        response = self.response()

        response.candidates.append(
            response.candidates[0]
        )

        self.mock_client.models.generate_content.return_value = (
            response
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_blocked_prompt(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(

                prompt_feedback=SimpleNamespace(

                    block_reason="SAFETY",

                ),

            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_unsuccessful_finish_reason(self):

        for reason in (
            "SAFETY",
            "MAX_TOKENS",
            "IMAGE_SAFETY",
            None,
        ):

            with self.subTest(reason=reason):

                self.mock_client.models.generate_content.return_value = (
                    self.response(
                        finish_reason=reason
                    )
                )

                with self.assertRaises(
                    IllustrationProviderError
                ):

                    self.provider.generate_illustration(
                        self.request
                    )

    def test_no_image_parts(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(
                parts=[]
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_multiple_images_blocked(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(

                parts=[

                    self.image_part(),

                    self.image_part(),

                ],

            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_intermediate_thought_images_ignored(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(

                parts=[

                    self.image_part(
                        data=b"thought-image",
                        thought=True,
                    ),

                    self.image_part(
                        data=b"final-image",
                    ),

                ],

            )
        )

        result = self.provider.generate_illustration(
            self.request
        )

        self.assertEqual(
            result.image_bytes,
            b"final-image",
        )

    def test_empty_image_blocked(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(
                parts=[
                    self.image_part(data=b"")
                ]
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_unsupported_image_type(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(
                parts=[
                    self.image_part(
                        content_type="image/svg+xml"
                    )
                ]
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_oversized_image_blocked(self):

        self.mock_client.models.generate_content.return_value = (
            self.response(
                parts=[
                    self.image_part(
                        data=b"x" * (
                            MAX_IMAGE_BYTES + 1
                        )
                    )
                ]
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

    def test_provider_failure_wrapped(self):

        self.mock_client.models.generate_content.side_effect = (
            RuntimeError(
                "Sensitive internal provider error"
            )
        )

        with self.assertRaises(
            IllustrationProviderError
        ) as error:

            self.provider.generate_illustration(
                self.request
            )

        self.assertNotIn(
            "Sensitive internal provider error",
            str(error.exception),
        )

    def test_close_releases_client(self):

        self.provider.close()

        self.mock_client.close.assert_called_once()

    def test_close_is_idempotent(self):

        self.provider.close()

        self.provider.close()

        self.mock_client.close.assert_called_once()

    def test_closed_provider_blocks_generation(self):

        self.provider.close()

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.provider.generate_illustration(
                self.request
            )

        self.mock_client.models.generate_content.assert_not_called()


class TestIllustrationProviderFactory(
    unittest.TestCase
):

    @patch(
        "app.services.ai.provider.GeminiIllustrationProvider"
    )

    @patch(
        "app.services.ai.provider.get_ai_settings"
    )

    def test_configured_image_provider(
        self,
        mock_settings,
        mock_provider,
    ):

        mock_settings.return_value = SimpleNamespace(

            GEMINI_API_KEY=SecretStr("test-key"),

            GEMINI_MODEL="text-model",

            GEMINI_IMAGE_MODEL="image-model",

        )

        result = get_illustration_provider()

        mock_provider.assert_called_once_with(

            api_key="test-key",

            model_name="image-model",

        )

        self.assertIs(
            result,
            mock_provider.return_value,
        )

    @patch(
        "app.services.ai.provider.get_ai_settings"
    )

    def test_missing_image_model_configuration(
        self,
        mock_settings,
    ):

        mock_settings.return_value = SimpleNamespace(

            GEMINI_API_KEY=SecretStr("test-key"),

            GEMINI_IMAGE_MODEL="",

        )

        with self.assertRaises(
            IllustrationProviderConfigurationError
        ):

            get_illustration_provider()


if __name__ == "__main__":

    unittest.main(verbosity=2)