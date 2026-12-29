import json
import unittest
import uuid

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import SecretStr

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.ai.base import (
    AIProviderError,
)

from app.services.ai.storybook_base import (
    StorybookAIProvider,
)

from app.services.ai.gemini_storybook import (
    GeminiStorybookProvider,
    GEMINI_STORYBOOK_RESPONSE_SCHEMA,
    STORYBOOK_TEMPERATURE,
    STORYBOOK_MAX_OUTPUT_TOKENS,
)

from app.services.storybook_config import (
    StorybookConfigurationError,
    get_age_band_config,
)

from app.services.storybook_knowledge import (
    StorybookFact,
    StorybookKnowledgeSelection,
)


class TestGeminiStorybookProvider(unittest.TestCase):

    def setUp(self):

        self.fact_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.fact = StorybookFact(

            fact_id=self.fact_id,

            fact_text="Jaipur is the capital of Rajasthan.",

            fact_fingerprint="a" * 64,

            source_id=self.source_id,

            source_url="https://example.com/test-source",

            publisher="Simulated Test Publisher",

            source_title="Simulated Test Source",

            attribution_required=True,

            attribution_text="Simulated source attribution.",
        )

        self.selection = StorybookKnowledgeSelection(

            destination_id=uuid.uuid4(),

            destination_name="Rajasthan",

            category_id=uuid.uuid4(),

            category_name="Geography",

            age_band="4-6",

            language_code="en",

            facts=(self.fact,),

            selected_at=datetime.now(timezone.utc),
        )

        # Mock the constructor inherited from
        # the existing GeminiProvider.

        client_patcher = patch(
            "app.services.ai.gemini_provider.genai.Client"
        )

        self.mock_client_factory = (
            client_patcher.start()
        )

        self.addCleanup(
            client_patcher.stop
        )

        self.mock_client = (
            self.mock_client_factory.return_value
        )

        self.provider = GeminiStorybookProvider(

            api_key="simulated-test-api-key",

            model_name="gemini-test-model",
        )

        self.valid_response = {

            "title": "Our Magical Rajasthan Journey",

            "description": (
                "A simulated educational adventure."
            ),

            "pages": [
                {
                    "page_number": 1,

                    "page_text": (
                        "Choo-choo! Jaipur is "
                        "the capital of Rajasthan."
                    ),

                    "illustration_prompt": (
                        "A colourful fictional train "
                        "arriving in Jaipur."
                    ),

                    "alt_text": (
                        "A colourful little train."
                    ),

                    "fact_ids": [
                        str(self.fact_id),
                    ],
                }
            ],

            "activities": [
                {
                    "sequence": 1,

                    "page_number": 1,

                    "activity_type": "multiple_choice",

                    "question": (
                        "What is the capital of Rajasthan?"
                    ),

                    "options": [
                        "Jaipur",
                        "Mumbai",
                        "Kolkata",
                    ],

                    "correct_option_index": 0,

                    "explanation": (
                        "Jaipur is the capital of Rajasthan."
                    ),

                    "fact_ids": [
                        str(self.fact_id),
                    ],
                }
            ],
        }

        self.set_mock_response(
            self.valid_response
        )

    def set_mock_response(self, payload):

        self.mock_client.models.generate_content.return_value = (
            SimpleNamespace(
                text=json.dumps(payload)
            )
        )

    def get_request_payload(self):

        arguments = (
            self.mock_client.models
            .generate_content.call_args.kwargs
        )

        return json.loads(
            arguments["contents"]
        )

    # ------------------------------------
    # Provider and schema configuration
    # ------------------------------------

    def test_provider_implements_interface(self):

        self.assertIsInstance(
            self.provider,
            StorybookAIProvider,
        )

    def test_valid_storybook_response(self):

        response = self.provider.generate_storybook(
            self.selection
        )

        self.assertIsInstance(
            response,
            StorybookGenerationResponse,
        )

        self.assertEqual(
            response.title,
            self.valid_response["title"],
        )

        self.assertEqual(
            response.pages[0].fact_ids[0],
            self.fact_id,
        )

        self.assertEqual(
            response.activities[0].correct_option_index,
            0,
        )

    def test_configured_model_used(self):

        self.provider.generate_storybook(
            self.selection
        )

        arguments = (
            self.mock_client.models
            .generate_content.call_args.kwargs
        )

        self.assertEqual(
            arguments["model"],
            "gemini-test-model",
        )

    def test_generation_configuration(self):

        self.provider.generate_storybook(
            self.selection
        )

        arguments = (
            self.mock_client.models
            .generate_content.call_args.kwargs
        )

        config = arguments["config"]

        self.assertEqual(
            config.temperature,
            STORYBOOK_TEMPERATURE,
        )

        self.assertEqual(
            config.max_output_tokens,
            STORYBOOK_MAX_OUTPUT_TOKENS,
        )

        self.assertEqual(
            config.response_mime_type,
            "application/json",
        )

        self.assertEqual(
            config.response_schema,
            GEMINI_STORYBOOK_RESPONSE_SCHEMA,
        )

        self.assertTrue(
            config.system_instruction
        )

    def test_response_schema_has_no_additional_properties(self):

        schema = (
            GEMINI_STORYBOOK_RESPONSE_SCHEMA
            .model_dump(
                exclude_none=True,
                by_alias=True,
            )
        )

        normalized = json.dumps(
            schema
        ).replace(
            "_",
            "",
        ).lower()

        self.assertNotIn(
            "additionalproperties",
            normalized,
        )

    # ------------------------------------
    # Generation context
    # ------------------------------------

    def test_destination_and_category_context(self):

        self.provider.generate_storybook(
            self.selection
        )

        payload = self.get_request_payload()

        self.assertEqual(
            payload["destination"],
            "Rajasthan",
        )

        self.assertEqual(
            payload["learning_category"],
            "Geography",
        )

        self.assertEqual(
            payload["language_code"],
            "en",
        )

    def test_age_specific_configuration(self):

        for age_band in (
            "4-6",
            "7-8",
            "9-10",
        ):

            with self.subTest(age_band=age_band):

                selection = replace(
                    self.selection,
                    age_band=age_band,
                )

                self.provider.generate_storybook(
                    selection
                )

                payload = (
                    self.get_request_payload()
                )

                expected = get_age_band_config(
                    age_band
                )

                self.assertEqual(
                    payload["age_band"],
                    age_band,
                )

                self.assertEqual(
                    payload["configuration"][
                        "max_words_per_page"
                    ],
                    expected.max_words_per_page,
                )

                self.assertEqual(
                    payload["configuration"][
                        "max_pages"
                    ],
                    expected.max_pages,
                )

                self.assertEqual(
                    payload["configuration"][
                        "min_pages"
                    ],
                    expected.min_pages,
                )

                self.assertEqual(
                    payload["configuration"][
                        "max_activities"
                    ],
                    expected.max_activities,
                )

    def test_writing_guidelines_included(self):

        self.provider.generate_storybook(
            self.selection
        )

        payload = self.get_request_payload()

        self.assertTrue(
            payload["writing_guidelines"]
        )

        self.assertIn(
            "Use short and simple sentences.",
            payload["writing_guidelines"],
        )

    def test_only_minimal_fact_context_sent(self):

        self.provider.generate_storybook(
            self.selection
        )

        payload = self.get_request_payload()

        self.assertEqual(

            payload["approved_facts"],

            [
                {
                    "fact_id": str(self.fact_id),

                    "fact_text": self.fact.fact_text,
                }
            ],
        )

        serialized = json.dumps(payload)

        self.assertNotIn(
            self.fact.source_url,
            serialized,
        )

        self.assertNotIn(
            self.fact.fact_fingerprint,
            serialized,
        )

        self.assertNotIn(
            self.fact.attribution_text,
            serialized,
        )

        self.assertNotIn(
            str(self.source_id),
            serialized,
        )

        self.assertNotIn(
            "simulated-test-api-key",
            serialized,
        )

    # ------------------------------------
    # Invalid provider input
    # ------------------------------------

    def test_invalid_selection_type(self):

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                None
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_empty_knowledge_selection(self):

        selection = replace(
            self.selection,
            facts=(),
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_invalid_age_band(self):

        selection = replace(
            self.selection,
            age_band="11-15",
        )

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_invalid_language(self):

        selection = replace(
            self.selection,
            language_code="invalid",
        )

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_blank_destination(self):

        selection = replace(
            self.selection,
            destination_name="   ",
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_blank_category(self):

        selection = replace(
            self.selection,
            category_name="   ",
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_duplicate_fact_ids(self):

        selection = replace(
            self.selection,
            facts=(
                self.fact,
                self.fact,
            ),
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_blank_fact_text(self):

        invalid_fact = replace(
            self.fact,
            fact_text=" ",
        )

        selection = replace(
            self.selection,
            facts=(invalid_fact,),
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    def test_context_limit_enforced(self):

        facts = tuple(
            replace(
                self.fact,
                fact_id=uuid.uuid4(),
                fact_text=f"Simulated fact {index}.",
            )
            for index in range(13)
        )

        selection = replace(
            self.selection,
            facts=facts,
        )

        with self.assertRaises(ValueError):

            self.provider.generate_storybook(
                selection
            )

        self.mock_client.models.generate_content.assert_not_called()

    # ------------------------------------
    # Invalid model responses
    # ------------------------------------

    def test_empty_response_rejected(self):

        for response_text in (
            None,
            "",
            "   ",
        ):

            with self.subTest(value=response_text):

                self.mock_client.models.generate_content.return_value = (
                    SimpleNamespace(
                        text=response_text
                    )
                )

                with self.assertRaisesRegex(
                    AIProviderError,
                    "empty storybook response",
                ):

                    self.provider.generate_storybook(
                        self.selection
                    )

    def test_invalid_json_rejected(self):

        self.mock_client.models.generate_content.return_value = (
            SimpleNamespace(
                text='{"title":'
            )
        )

        with self.assertRaisesRegex(
            AIProviderError,
            "invalid structured storybook response",
        ):

            self.provider.generate_storybook(
                self.selection
            )

    def test_missing_required_fields_rejected(self):

        del self.valid_response["pages"]

        self.set_mock_response(
            self.valid_response
        )

        with self.assertRaises(
            AIProviderError
        ):

            self.provider.generate_storybook(
                self.selection
            )

    def test_unknown_page_fact_id_rejected(self):

        self.valid_response["pages"][0]["fact_ids"] = [
            str(uuid.uuid4()),
        ]

        self.set_mock_response(
            self.valid_response
        )

        with self.assertRaisesRegex(
            AIProviderError,
            "unrecognized page supporting fact ID",
        ):

            self.provider.generate_storybook(
                self.selection
            )

    def test_unknown_activity_fact_id_rejected(self):

        self.valid_response["activities"][0]["fact_ids"] = [
            str(uuid.uuid4()),
        ]

        self.set_mock_response(
            self.valid_response
        )

        with self.assertRaisesRegex(
            AIProviderError,
            "unrecognized activity supporting fact ID",
        ):

            self.provider.generate_storybook(
                self.selection
            )

    def test_publication_status_spoofing_blocked(self):

        self.valid_response["status"] = "published"

        self.set_mock_response(
            self.valid_response
        )

        with self.assertRaises(
            AIProviderError
        ):

            self.provider.generate_storybook(
                self.selection
            )

    def test_end_of_story_activity_supported(self):

        self.valid_response["activities"][0][
            "page_number"
        ] = None

        self.set_mock_response(
            self.valid_response
        )

        response = self.provider.generate_storybook(
            self.selection
        )

        self.assertIsNone(
            response.activities[0].page_number
        )

    def test_provider_request_failure(self):

        self.mock_client.models.generate_content.side_effect = (
            RuntimeError(
                "Simulated provider failure."
            )
        )

        with self.assertRaisesRegex(
            AIProviderError,
            "storybook generation request failed",
        ):

            self.provider.generate_storybook(
                self.selection
            )

    # ------------------------------------
    # Resource management
    # ------------------------------------

    def test_provider_close(self):

        self.provider.close()

        self.mock_client.close.assert_called_once()


class TestStorybookProviderFactory(unittest.TestCase):

    @patch("app.services.ai.provider.GeminiStorybookProvider")
    @patch("app.services.ai.provider.get_ai_settings")
    def test_storybook_provider_factory(
        self,
        mock_settings,
        mock_provider,
    ):

        from app.services.ai.provider import (
            get_storybook_provider,
        )

        mock_settings.return_value = SimpleNamespace(

            GEMINI_API_KEY=SecretStr(
                "simulated-test-api-key"
            ),

            GEMINI_MODEL="gemini-test-model",
        )

        result = get_storybook_provider()

        mock_provider.assert_called_once_with(

            api_key="simulated-test-api-key",

            model_name="gemini-test-model",
        )

        self.assertIs(
            result,
            mock_provider.return_value,
        )

    @patch("app.services.ai.provider.GeminiStorybookProvider")
    @patch("app.services.ai.provider.get_ai_settings")
    def test_missing_model_configuration(
        self,
        mock_settings,
        mock_provider,
    ):

        from app.services.ai.provider import (
            get_storybook_provider,
        )

        mock_settings.return_value = SimpleNamespace(

            GEMINI_API_KEY=SecretStr(
                "simulated-test-api-key"
            ),

            GEMINI_MODEL=" ",
        )

        with self.assertRaises(ValueError):

            get_storybook_provider()

        mock_provider.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)