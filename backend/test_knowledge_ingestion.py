
import unittest
import uuid

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource

from app.services.ai.base import AIProvider

from app.services.knowledge_extraction import (
    ExtractedFact,
)

from app.services.knowledge_ingestion import (
    ingest_knowledge,
)

from app.services.knowledge_persistence import (
    persist_knowledge_facts,
)


SOURCE_URL = "https://example.com/test-source"

SOURCE_TEXT = (
    "Jaipur is the capital of Rajasthan. "
    "Rajasthan is located in northwestern India."
)

FACT_TEXT = "Jaipur is the capital of Rajasthan."


class KnowledgeTestBase(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.provider = MagicMock(spec=AIProvider)

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.source_id = uuid.uuid4()

        self.destination = MagicMock(
            spec=Destination
        )

        self.destination.id = self.destination_id
        self.destination.name = "Rajasthan"
        self.destination.is_active = True
        self.destination.is_playable = True

        self.category = MagicMock(
            spec=LearningCategory
        )

        self.category.id = self.category_id
        self.category.name = "Geography"

        self.source = MagicMock(
            spec=KnowledgeSource
        )

        self.source.id = self.source_id
        self.source.source_url = SOURCE_URL
        self.source.verification_status = "approved"
        self.source.robots_allowed = True

        self.source.license_info = (
            "Simulated test permission"
        )

        self.source.policy_url = (
            "https://example.com/policy"
        )

        self.source.review_notes = (
            "Mock source for automated testing only."
        )

        self.source.reviewed_at = datetime.now(
            timezone.utc
        )

        self.source.robots_checked_at = datetime.now(
            timezone.utc
        )

        self.fact = ExtractedFact(
            fact_text=FACT_TEXT,
            evidence_excerpt=FACT_TEXT,
            source_locator=SOURCE_URL,
        )

        self.db.get.side_effect = self.get_record

    def get_record(self, model, record_id):

        records = {
            Destination: self.destination,
            LearningCategory: self.category,
            KnowledgeSource: self.source,
        }

        return records.get(model)


class TestKnowledgePersistence(KnowledgeTestBase):

    def setUp(self):

        super().setUp()

        self.source_query = MagicMock()
        self.existing_query = MagicMock()

        self.source_query.scalar_one_or_none.return_value = (
            self.source
        )

        self.existing_query.scalars.return_value.all.return_value = []

        self.db.execute.side_effect = [
            self.source_query,
            self.existing_query,
        ]

        url_patch = patch(
            "app.services.knowledge_persistence."
            "validate_source_url",
            return_value=True,
        )

        self.mock_validate_url = url_patch.start()

        self.addCleanup(url_patch.stop)

    def persist(self, facts=None):

        return persist_knowledge_facts(
            db=self.db,
            knowledge_source_id=self.source_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            source_url=SOURCE_URL,
            source_text=SOURCE_TEXT,
            facts=(
                [self.fact]
                if facts is None
                else facts
            ),
        )

    def test_valid_fact_persistence(self):

        result = self.persist()

        self.assertEqual(
            result["inserted_count"], 1
        )

        self.db.add.assert_called_once()
        self.db.commit.assert_called_once()

    def test_new_fact_is_pending(self):

        self.persist()

        record = self.db.add.call_args.args[0]

        self.assertEqual(
            record.review_status, "pending"
        )

        self.assertIsNone(record.reviewed_at)
        self.assertIsNone(record.review_notes)

    def test_relationship_ids_preserved(self):

        self.persist()

        record = self.db.add.call_args.args[0]

        self.assertEqual(
            record.destination_id,
            self.destination_id,
        )

        self.assertEqual(
            record.category_id,
            self.category_id,
        )

        self.assertEqual(
            record.knowledge_source_id,
            self.source_id,
        )

    def test_pending_source_rejected(self):

        self.source.verification_status = "pending"

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_rejected_source_blocked(self):

        self.source.verification_status = "rejected"

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()

    def test_missing_license_blocked(self):

        self.source.license_info = None

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()

    def test_robots_permission_required(self):

        self.source.robots_allowed = False

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()

    def test_source_url_mismatch(self):

        self.source.source_url = (
            "https://example.com/different-source"
        )

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()

    def test_fabricated_evidence_rejected(self):

        invalid_fact = ExtractedFact(
            fact_text="An unsupported statement.",
            evidence_excerpt="Fabricated evidence.",
            source_locator=SOURCE_URL,
        )

        with self.assertRaises(ValueError):
            self.persist([invalid_fact])

        self.db.add.assert_not_called()

    def test_existing_duplicate_skipped(self):

        existing_fact = MagicMock()

        existing_fact.fact_text = FACT_TEXT

        self.existing_query.scalars.return_value.all.return_value = [
            existing_fact
        ]

        result = self.persist()

        self.assertEqual(
            result["inserted_count"], 0
        )

        self.assertEqual(
            result["skipped_duplicates"], 1
        )

        self.db.add.assert_not_called()

    def test_case_insensitive_duplicate_skipped(self):

        existing_fact = MagicMock()

        existing_fact.fact_text = FACT_TEXT.upper()

        self.existing_query.scalars.return_value.all.return_value = [
            existing_fact
        ]

        result = self.persist()

        self.assertEqual(
            result["skipped_duplicates"], 1
        )

        self.db.add.assert_not_called()

    def test_inactive_destination_rejected(self):

        self.destination.is_active = False

        with self.assertRaises(ValueError):
            self.persist()

        self.db.add.assert_not_called()

    def test_coming_soon_destination_allowed(self):

        self.destination.is_playable = False

        result = self.persist()

        self.assertEqual(
            result["inserted_count"], 1
        )

    def test_commit_failure_rolls_back(self):

        self.db.commit.side_effect = RuntimeError(
            "Simulated database failure"
        )

        with self.assertRaises(RuntimeError):
            self.persist()

        self.db.rollback.assert_called_once()


class TestKnowledgeIngestion(KnowledgeTestBase):

    def setUp(self):

        super().setUp()

        module = (
            "app.services.knowledge_ingestion."
        )

        mocks = {
            "validate_url": patch(
                module + "validate_source_url",
                return_value=True,
            ),
            "retrieve": patch(
                module + "retrieve_approved_sources"
            ),
            "extract": patch(
                module + "extract_knowledge_facts"
            ),
            "persist": patch(
                module + "persist_knowledge_facts"
            ),
        }

        for name, patcher in mocks.items():

            setattr(
                self,
                "mock_" + name,
                patcher.start(),
            )

            self.addCleanup(patcher.stop)

        self.mock_retrieve.return_value = [
            {
                "status": "retrieved",
                "page": {
                    "source_url": SOURCE_URL,
                    "extracted_text": SOURCE_TEXT,
                },
            }
        ]

        self.mock_extract.return_value = {
            "accepted": [self.fact],
            "total_candidates": 1,
            "accepted_count": 1,
            "rejected_count": 0,
        }

        self.mock_persist.return_value = {
            "inserted_count": 1,
            "skipped_duplicates": 0,
            "review_status": "pending",
        }

    def ingest(self):

        return ingest_knowledge(
            db=self.db,
            provider=self.provider,
            destination_id=self.destination_id,
            category_id=self.category_id,
            knowledge_source_id=self.source_id,
        )

    def test_successful_ingestion(self):

        result = self.ingest()

        self.assertEqual(
            result["status"], "completed"
        )

        self.assertEqual(
            result["inserted_count"], 1
        )

        self.mock_retrieve.assert_called_once_with(
            self.db,
            knowledge_source_id=self.source_id,
        )
        self.mock_extract.assert_called_once()
        self.mock_persist.assert_called_once()

    def test_pending_source_blocks_ingestion(self):

        self.source.verification_status = "pending"

        with self.assertRaises(ValueError):
            self.ingest()

        self.mock_retrieve.assert_not_called()
        self.mock_extract.assert_not_called()
        self.mock_persist.assert_not_called()

    def test_missing_destination(self):

        self.destination = None

        with self.assertRaises(ValueError):
            self.ingest()

        self.mock_retrieve.assert_not_called()

    def test_missing_category(self):

        self.category = None

        with self.assertRaises(ValueError):
            self.ingest()

        self.mock_retrieve.assert_not_called()

    def test_retrieval_unavailable(self):

        self.mock_retrieve.return_value = []

        result = self.ingest()

        self.assertEqual(
            result["status"],
            "retrieval_unavailable",
        )

        self.mock_extract.assert_not_called()
        self.mock_persist.assert_not_called()

    def test_empty_source_text(self):

        self.mock_retrieve.return_value = [
            {
                "status": "retrieved",
                "page": {
                    "source_url": SOURCE_URL,
                    "extracted_text": "",
                },
            }
        ]

        result = self.ingest()

        self.assertEqual(
            result["status"],
            "no_readable_content",
        )

        self.mock_extract.assert_not_called()

    def test_no_valid_facts(self):

        self.mock_extract.return_value = {
            "accepted": [],
            "total_candidates": 1,
            "accepted_count": 0,
            "rejected_count": 1,
        }

        result = self.ingest()

        self.assertEqual(
            result["status"], "no_valid_facts"
        )

        self.mock_persist.assert_not_called()

    def test_correct_context_sent_to_ai(self):

        self.ingest()

        self.mock_extract.assert_called_once_with(
            provider=self.provider,
            source_text=SOURCE_TEXT,
            source_url=SOURCE_URL,
            destination_name="Rajasthan",
            category_name="Geography",
        )

    def test_source_approval_changed(self):

        def retrieve_and_revoke(
            db,
            knowledge_source_id=None,    
        ):

            self.source.verification_status = (
                "rejected"
            )

            return [
                {
                    "status": "retrieved",
                    "page": {
                        "source_url": SOURCE_URL,
                        "extracted_text": SOURCE_TEXT,
                    },
                }
            ]

        self.mock_retrieve.side_effect = (
            retrieve_and_revoke
        )

        with self.assertRaises(ValueError):
            self.ingest()

        self.mock_extract.assert_not_called()
        self.mock_persist.assert_not_called()

    def test_ai_failure_prevents_persistence(self):

        self.mock_extract.side_effect = RuntimeError(
            "Simulated AI failure"
        )

        with self.assertRaises(RuntimeError):
            self.ingest()

        self.mock_persist.assert_not_called()

    def test_persistence_failure_propagates(self):

        self.mock_persist.side_effect = RuntimeError(
            "Simulated persistence failure"
        )

        with self.assertRaises(RuntimeError):
            self.ingest()

        self.db.rollback.assert_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
