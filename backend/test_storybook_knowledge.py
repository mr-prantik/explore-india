import unittest
import uuid

from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.storybook_knowledge import (
    generate_fact_fingerprint,
    normalize_fact_key,
)


class TestStorybookKnowledge(unittest.TestCase):

    def setUp(self):

        self.fact = SimpleNamespace(

            id=uuid.uuid4(),

            destination_id=uuid.uuid4(),

            category_id=uuid.uuid4(),

            knowledge_source_id=uuid.uuid4(),

            fact_text="Simulated educational fact.",

            evidence_excerpt="Simulated supporting evidence.",

            source_locator="https://example.com/test-source",

            review_status="approved",

            reviewed_at=datetime.now(timezone.utc),

            reviewed_by=uuid.uuid4(),
        )

    def test_fingerprint_is_deterministic(self):

        first = generate_fact_fingerprint(self.fact)

        second = generate_fact_fingerprint(self.fact)

        self.assertEqual(first, second)

    def test_fingerprint_is_valid_sha256(self):

        fingerprint = generate_fact_fingerprint(
            self.fact
        )

        self.assertEqual(len(fingerprint), 64)

        self.assertTrue(
            all(
                character in "0123456789abcdef"
                for character in fingerprint
            )
        )

    def test_all_content_changes_detected(self):

        changes = {

            "id": uuid.uuid4(),

            "destination_id": uuid.uuid4(),

            "category_id": uuid.uuid4(),

            "knowledge_source_id": uuid.uuid4(),

            "fact_text": "Modified educational fact.",

            "evidence_excerpt": "Modified evidence.",

            "source_locator": (
                "https://example.com/modified-source"
            ),
        }

        original = generate_fact_fingerprint(
            self.fact
        )

        for field, new_value in changes.items():

            with self.subTest(field=field):

                previous_value = getattr(
                    self.fact,
                    field,
                )

                setattr(
                    self.fact,
                    field,
                    new_value,
                )

                self.assertNotEqual(
                    generate_fact_fingerprint(self.fact),
                    original,
                )

                setattr(
                    self.fact,
                    field,
                    previous_value,
                )

    def test_review_audit_changes_preserve_fingerprint(self):

        original = generate_fact_fingerprint(
            self.fact
        )

        self.fact.reviewed_by = uuid.uuid4()

        self.fact.reviewed_at = datetime.now(
            timezone.utc
        )

        self.fact.review_status = "rejected"

        self.assertEqual(
            generate_fact_fingerprint(self.fact),
            original,
        )

    def test_duplicate_normalization(self):

        self.assertEqual(
            normalize_fact_key(
                "  Rajasthan   IS a state.  "
            ),
            normalize_fact_key(
                "rajasthan is a state."
            ),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)