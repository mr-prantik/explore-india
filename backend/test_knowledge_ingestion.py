import unittest
import uuid

from datetime import datetime, timedelta, timezone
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

from app.services.source_permissions import (
    SourcePermissionError,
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

        self.source.license_name = (
            "Simulated Test License"
        )

        self.source.automated_retrieval_allowed = True

        self.source.ai_processing_allowed = True

        self.source.evidence_storage_allowed = True

        self.source.educational_adaptation_allowed = True

        self.source.commercial_use_allowed = True

        self.source.attribution_required = True

        self.source.attribution_text = (
            "Simulated Test Publisher"
        )

        self.source.permission_reviewed_at = (
            datetime.now(timezone.utc)
            - timedelta(days=1)
        )

        self.source.permission_expires_at = (
            datetime.now(timezone.utc)
            + timedelta(days=30)
        )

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

    def get_record(self, model, record_id, **kwargs):

        records = {
            Destination: self.destination,
            LearningCategory: self.category,
            KnowledgeSource: self.source,
        }

        record = records.get(model)

        if record is None:

            return None

        if record.id != record_id:

            return None

        return record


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


    def test_storage_permission_denied(self):
        self.source.evidence_storage_allowed = False
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_storage_permission_unknown(self):
        self.source.evidence_storage_allowed = None
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.db.add.assert_not_called()

    def test_storage_expired(self):
        self.source.permission_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.db.add.assert_not_called()

    def test_storage_requires_retrieval_and_ai(self):
        for field in ("automated_retrieval_allowed", "ai_processing_allowed"):
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    setattr(self.source, field, value)
                    self.db.execute.side_effect = [self.source_query, self.existing_query]
                    with self.assertRaises(SourcePermissionError):
                        self.persist()
                    setattr(self.source, field, True)
        self.db.add.assert_not_called()

    def test_storage_missing_attribution(self):
        self.source.attribution_text = None
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.db.add.assert_not_called()

    def test_storage_stage_isolation(self):
        self.source.educational_adaptation_allowed = False
        self.source.commercial_use_allowed = False
        self.assertEqual(self.persist()["inserted_count"], 1)

    def test_storage_expiry_after_flush(self):
        def expire():
            self.source.permission_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.flush.side_effect = expire
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.db.add.assert_called_once()
        self.db.flush.assert_called_once()
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_storage_flush_failure(self):
        self.db.flush.side_effect = RuntimeError("Simulated flush failure")
        with self.assertRaises(RuntimeError):
            self.persist()
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_storage_refreshes_locked_source(self):
        self.persist()
        statement = self.db.execute.call_args_list[0].args[0]
        self.assertIs(statement.get_execution_options()["populate_existing"], True)
        self.assertIn("FOR UPDATE", str(statement))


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

    
    # ---------------------------------------------
    # Initial ingestion permission enforcement
    # ---------------------------------------------

    def assert_ingestion_permission_blocked(self):

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_retrieve.assert_not_called()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called()

    def test_denied_ai_processing_permission(self):

        self.source.ai_processing_allowed = False

        self.assert_ingestion_permission_blocked()

    def test_unknown_ai_processing_permission(self):

        self.source.ai_processing_allowed = None

        self.assert_ingestion_permission_blocked()

    def test_invalid_ai_processing_permission_type(self):

        self.source.ai_processing_allowed = 1

        self.assert_ingestion_permission_blocked()

    def test_denied_retrieval_permission(self):

        self.source.automated_retrieval_allowed = False

        self.assert_ingestion_permission_blocked()

    def test_unknown_retrieval_permission(self):

        self.source.automated_retrieval_allowed = None

        self.assert_ingestion_permission_blocked()

    def test_denied_evidence_storage_permission(self):

        self.source.evidence_storage_allowed = False

        self.assert_ingestion_permission_blocked()

    def test_unknown_evidence_storage_permission(self):

        self.source.evidence_storage_allowed = None

        self.assert_ingestion_permission_blocked()

    def test_expired_source_permissions(self):

        self.source.permission_expires_at = (
            datetime.now(timezone.utc)
            - timedelta(days=1)
        )

        self.assert_ingestion_permission_blocked()

    def test_missing_license_name(self):

        self.source.license_name = None

        self.assert_ingestion_permission_blocked()

    def test_missing_license_information(self):

        self.source.license_info = None

        self.assert_ingestion_permission_blocked()

    def test_invalid_policy_url(self):

        self.source.policy_url = (
            "http://example.com/policy"
        )

        self.assert_ingestion_permission_blocked()

    def test_missing_permission_review_timestamp(self):

        self.source.permission_reviewed_at = None

        self.assert_ingestion_permission_blocked()

    def test_unknown_attribution_requirement(self):

        self.source.attribution_required = None

        self.assert_ingestion_permission_blocked()

    def test_missing_required_attribution(self):

        self.source.attribution_required = True

        self.source.attribution_text = None

        self.assert_ingestion_permission_blocked()

    def test_stored_robots_permission_denied(self):

        self.source.robots_allowed = False

        self.assert_ingestion_permission_blocked()

    def test_rejected_source_blocks_ingestion(self):

        self.source.verification_status = "rejected"

        self.assert_ingestion_permission_blocked()

    def test_missing_source_blocks_ingestion(self):

        self.source = None

        self.assert_ingestion_permission_blocked()

    def test_unconfigured_source_blocks_ingestion(self):

        self.mock_validate_url.return_value = False

        self.assert_ingestion_permission_blocked()

    def test_no_fixed_permission_expiration(self):

        self.source.permission_expires_at = None

        result = self.ingest()

        self.assertEqual(
            result["status"],
            "completed",
        )

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_called_once()

    def test_ingestion_stage_isolation(self):

        # Storybook permissions are checked
        # separately from candidate fact ingestion.

        self.source.educational_adaptation_allowed = False

        self.source.commercial_use_allowed = False

        result = self.ingest()

        self.assertEqual(
            result["status"],
            "completed",
        )

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_called_once()

    # ---------------------------------------------
    # Permission changes during retrieval
    # ---------------------------------------------

    def test_ai_permission_revoked_during_retrieval(self):

        def retrieve_and_revoke(*args, **kwargs):

            self.source.ai_processing_allowed = False

            return self.mock_retrieve.return_value

        self.mock_retrieve.side_effect = (
            retrieve_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_retrieve.assert_called_once()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

    def test_storage_permission_revoked_during_retrieval(self):

        def retrieve_and_revoke(*args, **kwargs):

            self.source.evidence_storage_allowed = False

            return self.mock_retrieve.return_value

        self.mock_retrieve.side_effect = (
            retrieve_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

    def test_permission_expired_during_retrieval(self):

        def retrieve_and_expire(*args, **kwargs):

            self.source.permission_expires_at = (
                datetime.now(timezone.utc)
                - timedelta(seconds=1)
            )

            return self.mock_retrieve.return_value

        self.mock_retrieve.side_effect = (
            retrieve_and_expire
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

    def test_source_url_changed_during_retrieval(self):

        def retrieve_and_change_url(*args, **kwargs):

            self.source.source_url = (
                "https://example.com/changed-source"
            )

            return self.mock_retrieve.return_value

        self.mock_retrieve.side_effect = (
            retrieve_and_change_url
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

    # ---------------------------------------------
    # Permission changes during AI processing
    # ---------------------------------------------

    def test_source_revoked_during_ai_processing(self):

        def extract_and_revoke(*args, **kwargs):

            self.source.verification_status = "rejected"

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_not_called()

    def test_ai_permission_revoked_during_ai_processing(self):

        def extract_and_revoke(*args, **kwargs):

            self.source.ai_processing_allowed = False

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_not_called()

    def test_storage_permission_revoked_during_ai_processing(self):

        def extract_and_revoke(*args, **kwargs):

            self.source.evidence_storage_allowed = False

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_not_called()

    def test_permission_expired_during_ai_processing(self):

        def extract_and_expire(*args, **kwargs):

            self.source.permission_expires_at = (
                datetime.now(timezone.utc)
                - timedelta(seconds=1)
            )

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_expire
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_persist.assert_not_called()

    def test_source_url_changed_during_ai_processing(self):

        def extract_and_change_url(*args, **kwargs):

            self.source.source_url = (
                "https://example.com/changed-source"
            )

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_change_url
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_persist.assert_not_called()

    def test_source_deleted_during_ai_processing(self):

        def extract_and_delete(*args, **kwargs):

            self.source = None

            return self.mock_extract.return_value

        self.mock_extract.side_effect = (
            extract_and_delete
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_persist.assert_not_called()

    def test_no_valid_facts_still_rechecks_permissions(self):

        def extract_and_revoke(*args, **kwargs):

            self.source.ai_processing_allowed = False

            return {
                "accepted": [],
                "total_candidates": 1,
                "accepted_count": 0,
                "rejected_count": 1,
            }

        self.mock_extract.side_effect = (
            extract_and_revoke
        )

        with self.assertRaises(SourcePermissionError):

            self.ingest()

        self.mock_persist.assert_not_called()

    # ---------------------------------------------
    # Permission checkpoint verification
    # ---------------------------------------------

    def test_all_three_permission_checkpoints(self):

        result = self.ingest()

        self.assertEqual(
            result["status"],
            "completed",
        )

        source_lookups = [
            call
            for call in self.db.get.call_args_list
            if call.args[0] is KnowledgeSource
        ]

        self.assertEqual(
            len(source_lookups),
            3,
        )

        for call in source_lookups:

            self.assertEqual(
                call.args[1],
                self.source_id,
            )

            self.assertIs(
                call.kwargs.get("populate_existing"),
                True,
            )

        self.mock_retrieve.assert_called_once()

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_called_once()

    def test_permission_refresh_failure_before_ai(self):

        original_get_record = self.get_record

        source_lookup_count = 0

        def get_record_with_failure(
            model,
            record_id,
            **kwargs,
        ):

            nonlocal source_lookup_count

            if model is KnowledgeSource:

                source_lookup_count += 1

                if source_lookup_count == 2:

                    raise RuntimeError(
                        "Simulated database refresh failure"
                    )

            return original_get_record(
                model,
                record_id,
                **kwargs,
            )

        self.db.get.side_effect = (
            get_record_with_failure
        )

        with self.assertRaises(RuntimeError):

            self.ingest()

        self.mock_extract.assert_not_called()

        self.mock_persist.assert_not_called()

        self.db.rollback.assert_called()

    def test_permission_refresh_failure_after_ai(self):

        original_get_record = self.get_record

        source_lookup_count = 0

        def get_record_with_failure(
            model,
            record_id,
            **kwargs,
        ):

            nonlocal source_lookup_count

            if model is KnowledgeSource:

                source_lookup_count += 1

                if source_lookup_count == 3:

                    raise RuntimeError(
                        "Simulated database refresh failure"
                    )

            return original_get_record(
                model,
                record_id,
                **kwargs,
            )

        self.db.get.side_effect = (
            get_record_with_failure
        )

        with self.assertRaises(RuntimeError):

            self.ingest()

        self.mock_extract.assert_called_once()

        self.mock_persist.assert_not_called()

        self.db.rollback.assert_called()



if __name__ == "__main__":
    unittest.main(verbosity=2)
