
import unittest
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from app.schemas.ai_extraction import (
    FactCandidate,
    FactExtractionResponse,
)

from app.services.ai.base import AIProviderError

from app.services.ai.gemini_provider import (
    GeminiProvider,
)

from app.services.ai_fact_extraction import (
    extract_knowledge_facts,
)


SOURCE_TEXT = (
    "Kolkata is the capital of West Bengal. "
    "The Sundarbans contain mangrove forests. "
    "Durga Puja is an important festival "
    "celebrated in West Bengal."
)

SOURCE_URL = "https://example.com/test-source"


class TestAIFactExtraction(unittest.TestCase):

    def setUp(self):

        self.provider = MagicMock(
            spec=GeminiProvider
        )

    def extract(self):

        return extract_knowledge_facts(
            provider=self.provider,
            source_text=SOURCE_TEXT,
            source_url=SOURCE_URL,
            destination_name="West Bengal",
            category_name="Geography",
        )

    def test_valid_ai_response(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(
                facts=[
                    FactCandidate(
                        fact_text=(
                            "Kolkata is the capital "
                            "of West Bengal."
                        ),
                        evidence_excerpt=(
                            "Kolkata is the capital "
                            "of West Bengal."
                        ),
                    )
                ]
            )
        )

        result = self.extract()

        self.assertEqual(
            result["accepted_count"], 1
        )

        self.assertEqual(
            result["rejected_count"], 0
        )

    def test_fabricated_ai_evidence(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(
                facts=[
                    FactCandidate(
                        fact_text=(
                            "West Bengal has a desert."
                        ),
                        evidence_excerpt=(
                            "West Bengal has a desert."
                        ),
                    )
                ]
            )
        )

        result = self.extract()

        self.assertEqual(
            result["accepted_count"], 0
        )

        self.assertEqual(
            result["rejected_count"], 1
        )

    def test_duplicate_ai_facts(self):

        candidate = FactCandidate(
            fact_text=(
                "Kolkata is the capital of West Bengal."
            ),
            evidence_excerpt=(
                "Kolkata is the capital of West Bengal."
            ),
        )

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(
                facts=[candidate, candidate]
            )
        )

        result = self.extract()

        self.assertEqual(
            result["accepted_count"], 1
        )

        self.assertEqual(
            result["rejected_count"], 1
        )

    def test_empty_ai_response(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(facts=[])
        )

        result = self.extract()

        self.assertEqual(
            result["total_candidates"], 0
        )

    def test_review_status_pending(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(facts=[])
        )

        result = self.extract()

        self.assertEqual(
            result["review_status"], "pending"
        )

    def test_destination_and_category_preserved(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(facts=[])
        )

        result = self.extract()

        self.assertEqual(
            result["destination"], "West Bengal"
        )

        self.assertEqual(
            result["category"], "Geography"
        )

        self.assertEqual(
            result["source_url"], SOURCE_URL
        )

    def test_provider_receives_correct_context(self):

        self.provider.extract_facts.return_value = (
            FactExtractionResponse(facts=[])
        )

        self.extract()

        self.provider.extract_facts.assert_called_once_with(
            source_text=SOURCE_TEXT,
            destination_name="West Bengal",
            category_name="Geography",
        )

    def test_provider_failure(self):

        self.provider.extract_facts.side_effect = (
            AIProviderError("Simulated API failure")
        )

        with self.assertRaises(AIProviderError):
            self.extract()

    def test_empty_source_rejected_before_ai_call(self):

        with self.assertRaises(ValueError):

            extract_knowledge_facts(
                provider=self.provider,
                source_text="",
                source_url=SOURCE_URL,
                destination_name="West Bengal",
                category_name="Geography",
            )

        self.provider.extract_facts.assert_not_called()

    def test_schema_rejects_unexpected_fields(self):

        with self.assertRaises(ValidationError):

            FactCandidate(
                fact_text="Sample fact",
                evidence_excerpt="Sample evidence",
                review_status="approved",
            )

    @patch(
        "app.services.ai.gemini_provider.genai.Client"
    )
    def test_gemini_structured_response(self, mock_client):

        client = mock_client.return_value

        client.models.generate_content.return_value.text = (
            '{"facts": [{"fact_text": '
            '"Kolkata is the capital of West Bengal.", '
            '"evidence_excerpt": '
            '"Kolkata is the capital of West Bengal."}]}'
        )

        provider = GeminiProvider(
            api_key="test-key",
            model_name="test-model",
        )

        try:

            result = provider.extract_facts(
                source_text=SOURCE_TEXT,
                destination_name="West Bengal",
                category_name="Geography",
            )

            self.assertEqual(len(result.facts), 1)

            client.models.generate_content.assert_called_once()

        finally:

            provider.close()

    @patch(
        "app.services.ai.gemini_provider.genai.Client"
    )
    def test_gemini_invalid_json(self, mock_client):

        client = mock_client.return_value

        client.models.generate_content.return_value.text = (
            "This is not valid JSON."
        )

        provider = GeminiProvider(
            api_key="test-key",
            model_name="test-model",
        )

        try:

            with self.assertRaises(AIProviderError):

                provider.extract_facts(
                    source_text=SOURCE_TEXT,
                    destination_name="West Bengal",
                    category_name="Geography",
                )

        finally:

            provider.close()

    @patch(
        "app.services.ai.gemini_provider.genai.Client"
    )
    def test_gemini_empty_response(self, mock_client):

        client = mock_client.return_value

        client.models.generate_content.return_value.text = ""

        provider = GeminiProvider(
            api_key="test-key",
            model_name="test-model",
        )

        try:

            with self.assertRaises(AIProviderError):

                provider.extract_facts(
                    source_text=SOURCE_TEXT,
                    destination_name="West Bengal",
                    category_name="Geography",
                )

        finally:

            provider.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
