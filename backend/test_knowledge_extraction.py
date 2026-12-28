
import unittest

from app.services.knowledge_extraction import (
    ExtractedFact,
    normalize_text,
    validate_candidate_fact,
    process_fact_candidates,
    MAX_FACT_LENGTH,
    MAX_EVIDENCE_LENGTH,
    MAX_SOURCE_LOCATOR_LENGTH,
    MAX_FACTS_PER_PAGE,
)


class TestKnowledgeExtraction(unittest.TestCase):

    def setUp(self):
        self.source_url = "https://example.com/"

        self.source_text = (
            "Kolkata is the capital of West Bengal. "
            "The Sundarbans is known for its mangrove forests. "
            "Durga Puja is a major festival in West Bengal."
        )

        self.candidate = {
            "fact_text": (
                "Kolkata is the capital of West Bengal."
            ),
            "evidence_excerpt": (
                "Kolkata is the capital of West Bengal."
            ),
        }

    def validate(self, candidate):
        return validate_candidate_fact(
            candidate,
            self.source_text,
            self.source_url,
        )

    def test_valid_fact(self):
        result = self.validate(self.candidate)

        self.assertIsInstance(result, ExtractedFact)

        self.assertEqual(
            result.fact_text,
            self.candidate["fact_text"],
        )

        self.assertEqual(
            result.source_locator,
            self.source_url,
        )

    def test_whitespace_normalization(self):
        self.assertEqual(
            normalize_text("  Hello \n\t India  "),
            "Hello India",
        )

    def test_normalized_evidence(self):
        candidate = {
            **self.candidate,
            "evidence_excerpt": (
                "Kolkata is the capital\nof West Bengal."
            ),
        }

        result = self.validate(candidate)

        self.assertEqual(
            result.evidence_excerpt,
            self.candidate["evidence_excerpt"],
        )

    def test_fabricated_evidence(self):
        candidate = {
            **self.candidate,
            "evidence_excerpt": "Fabricated evidence.",
        }

        with self.assertRaisesRegex(
            ValueError,
            "Evidence was not found",
        ):
            self.validate(candidate)

    def test_empty_fact(self):
        candidate = {
            **self.candidate,
            "fact_text": "   ",
        }

        with self.assertRaisesRegex(
            ValueError,
            "Fact text cannot be empty",
        ):
            self.validate(candidate)

    def test_empty_evidence(self):
        candidate = {
            **self.candidate,
            "evidence_excerpt": "",
        }

        with self.assertRaisesRegex(
            ValueError,
            "Evidence cannot be empty",
        ):
            self.validate(candidate)

    def test_invalid_candidate_type(self):
        with self.assertRaises(ValueError):
            self.validate("Invalid candidate")

    def test_missing_fact_field(self):
        with self.assertRaises(ValueError):
            self.validate({
                "evidence_excerpt": "Sample evidence"
            })

    def test_invalid_fact_type(self):
        candidate = {
            **self.candidate,
            "fact_text": 123,
        }

        with self.assertRaises(ValueError):
            self.validate(candidate)

    def test_invalid_evidence_type(self):
        candidate = {
            **self.candidate,
            "evidence_excerpt": None,
        }

        with self.assertRaises(ValueError):
            self.validate(candidate)

    def test_oversized_fact(self):
        candidate = {
            **self.candidate,
            "fact_text": "x" * (MAX_FACT_LENGTH + 1),
        }

        with self.assertRaisesRegex(
            ValueError,
            "Fact exceeds",
        ):
            self.validate(candidate)

    def test_oversized_evidence(self):
        candidate = {
            **self.candidate,
            "evidence_excerpt": (
                "x" * (MAX_EVIDENCE_LENGTH + 1)
            ),
        }

        with self.assertRaisesRegex(
            ValueError,
            "Evidence exceeds",
        ):
            self.validate(candidate)

    def test_oversized_source_locator(self):
        with self.assertRaisesRegex(
            ValueError,
            "Source locator exceeds",
        ):
            validate_candidate_fact(
                self.candidate,
                self.source_text,
                "x" * (MAX_SOURCE_LOCATOR_LENGTH + 1),
            )

    def test_empty_source_text(self):
        with self.assertRaisesRegex(
            ValueError,
            "Source text cannot be empty",
        ):
            validate_candidate_fact(
                self.candidate,
                "",
                self.source_url,
            )

    def test_duplicate_candidates(self):
        result = process_fact_candidates(
            [self.candidate, self.candidate],
            self.source_text,
            self.source_url,
        )

        self.assertEqual(result["accepted_count"], 1)
        self.assertEqual(result["rejected_count"], 1)

    def test_case_insensitive_duplicates(self):
        duplicate = {
            **self.candidate,
            "fact_text": (
                self.candidate["fact_text"].upper()
            ),
        }

        result = process_fact_candidates(
            [self.candidate, duplicate],
            self.source_text,
            self.source_url,
        )

        self.assertEqual(result["accepted_count"], 1)
        self.assertEqual(result["rejected_count"], 1)

    def test_candidate_limit(self):
        candidates = [
            self.candidate
        ] * (MAX_FACTS_PER_PAGE + 1)

        with self.assertRaisesRegex(
            ValueError,
            "Too many fact candidates",
        ):
            process_fact_candidates(
                candidates,
                self.source_text,
                self.source_url,
            )

    def test_empty_candidate_list(self):
        result = process_fact_candidates(
            [],
            self.source_text,
            self.source_url,
        )

        self.assertEqual(result["total_candidates"], 0)
        self.assertEqual(result["accepted_count"], 0)
        self.assertEqual(result["rejected_count"], 0)

    def test_invalid_candidate_collection(self):
        with self.assertRaises(ValueError):
            process_fact_candidates(
                self.candidate,
                self.source_text,
                self.source_url,
            )

    def test_mixed_candidate_batch(self):
        candidates = [
            self.candidate,
            {
                "fact_text": "Unsupported fact.",
                "evidence_excerpt": "Invented evidence.",
            },
            {
                "fact_text": (
                    "Durga Puja is a major festival "
                    "in West Bengal."
                ),
                "evidence_excerpt": (
                    "Durga Puja is a major festival "
                    "in West Bengal."
                ),
            },
            self.candidate,
        ]

        result = process_fact_candidates(
            candidates,
            self.source_text,
            self.source_url,
        )

        self.assertEqual(result["total_candidates"], 4)
        self.assertEqual(result["accepted_count"], 2)
        self.assertEqual(result["rejected_count"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
