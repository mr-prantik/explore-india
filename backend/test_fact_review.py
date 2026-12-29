import unittest
import uuid

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from app.models.parent import Parent
from app.models.knowledge_fact import KnowledgeFact
from app.models.destination import Destination
from app.models.learning_category import LearningCategory

from app.schemas.knowledge_fact import (
    KnowledgeFactReviewRequest,
)

from app.services.fact_review import (
    FactNotFoundError,
    FactReviewError,
    validate_source_for_approval,
    review_knowledge_fact,
    get_knowledge_fact,
    list_knowledge_facts,
    get_knowledge_fact_statistics,
)


PERMISSIONS = (
            "automated_retrieval_allowed",
            "ai_processing_allowed",
            "evidence_storage_allowed",
            "educational_adaptation_allowed",
            "commercial_use_allowed",
        )


class TestFactReviewSchema(unittest.TestCase):

    def test_valid_approval_request(self):

        request = KnowledgeFactReviewRequest(
            decision="approved",
            review_notes="Verified against source evidence.",
        )

        self.assertEqual(request.decision, "approved")

    def test_valid_rejection_request(self):

        request = KnowledgeFactReviewRequest(
            decision="rejected",
            review_notes="Evidence does not support this fact.",
        )

        self.assertEqual(request.decision, "rejected")

    def test_invalid_decision(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="pending",
                review_notes="This decision is not permitted.",
            )

    def test_missing_review_notes(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="approved",
            )

    def test_short_review_notes(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="approved",
                review_notes="Valid",
            )

    def test_whitespace_review_notes(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="approved",
                review_notes=" " * 30,
            )

    def test_review_notes_are_trimmed(self):

        request = KnowledgeFactReviewRequest(
            decision="approved",
            review_notes="  Verified supporting evidence.  ",
        )

        self.assertEqual(
            request.review_notes,
            "Verified supporting evidence.",
        )

    def test_oversized_review_notes(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="approved",
                review_notes="a" * 5001,
            )

    def test_reviewer_identity_spoofing_blocked(self):

        with self.assertRaises(ValidationError):

            KnowledgeFactReviewRequest(
                decision="approved",
                review_notes="Verified supporting evidence.",
                reviewed_by=str(uuid.uuid4()),
            )


class TestFactReviewService(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.fact_id = uuid.uuid4()
        self.source_id = uuid.uuid4()
        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.reviewer_id = uuid.uuid4()

        self.source_url = (
            "https://example.com/test-source"
        )

        self.now = datetime.now(timezone.utc)

        self.reviewer = SimpleNamespace(
            id=self.reviewer_id,
            is_verified=True,
        )

        self.destination = SimpleNamespace(
            id=self.destination_id,
            is_active=True,
            is_playable=True,
        )

        self.category = SimpleNamespace(
            id=self.category_id,
            name="Geography",
        )

        self.source = SimpleNamespace(
            id=self.source_id,
            source_url=self.source_url,
            verification_status="approved",
            license_name="Simulated test license",
            automated_retrieval_allowed=True,
            ai_processing_allowed=True,
            evidence_storage_allowed=True,
            educational_adaptation_allowed=True,
            commercial_use_allowed=True,
            attribution_required=True,
            attribution_text="Simulated test attribution.",
            permission_reviewed_at=self.now,
            permission_expires_at=self.now + timedelta(days=30),
            robots_allowed=True,
            license_info="Simulated test license",
            policy_url="https://example.com/policy",
            review_notes="Simulated source approval.",
            reviewed_at=self.now,
            robots_checked_at=self.now,
        )

        self.fact = SimpleNamespace(
            id=self.fact_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            knowledge_source_id=self.source_id,
            fact_text="Rajasthan is a state in India.",
            evidence_excerpt=(
                "Rajasthan is a state in India."
            ),
            source_locator=self.source_url,
            review_status="pending",
            reviewed_by=None,
            reviewed_at=None,
            review_notes=None,
            created_at=self.now,
        )

        self.db.get.side_effect = self.get_record

        self.source_result = MagicMock()

        self.source_result.scalar_one_or_none.return_value = (
            self.source
        )

        self.fact_result = MagicMock()

        self.fact_result.scalar_one_or_none.return_value = (
            self.fact
        )

        self.db.execute.side_effect = [
            self.source_result,
            self.fact_result,
        ]

        self.url_patcher = patch(
            "app.services.fact_review.validate_source_url",
            return_value=True,
        )

        self.mock_validate_url = (
            self.url_patcher.start()
        )

        self.addCleanup(
            self.url_patcher.stop
        )

    def get_record(self, model, record_id):

        records = {
            Parent: self.reviewer,
            KnowledgeFact: self.fact,
            Destination: self.destination,
            LearningCategory: self.category,
        }

        return records.get(model)

    def perform_review(
        self,
        decision="approved",
        notes="Verified against supporting evidence.",
    ):

        return review_knowledge_fact(
            db=self.db,
            fact_id=self.fact_id,
            decision=decision,
            review_notes=notes,
            reviewed_by=self.reviewer_id,
        )

    def test_approve_pending_fact(self):

        result = self.perform_review()

        self.assertEqual(
            result.review_status,
            "approved",
        )

        self.db.commit.assert_called_once()

    def test_reject_pending_fact(self):

        result = self.perform_review(
            decision="rejected",
        )

        self.assertEqual(
            result.review_status,
            "rejected",
        )

        self.db.commit.assert_called_once()

    def test_reviewer_audit_fields(self):

        result = self.perform_review()

        self.assertEqual(
            result.reviewed_by,
            self.reviewer_id,
        )

        self.assertIsNotNone(
            result.reviewed_at
        )

        self.assertIsNotNone(
            result.reviewed_at.tzinfo
        )

        self.assertEqual(
            result.review_notes,
            "Verified against supporting evidence.",
        )

    def test_reject_previously_approved_fact(self):

        self.fact.review_status = "approved"

        result = self.perform_review(
            decision="rejected",
        )

        self.assertEqual(
            result.review_status,
            "rejected",
        )

    def test_reapprove_rejected_fact(self):

        self.fact.review_status = "rejected"

        result = self.perform_review()

        self.assertEqual(
            result.review_status,
            "approved",
        )

    def test_pending_source_blocks_approval(self):

        self.source.verification_status = "pending"

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

        self.assertEqual(
            self.fact.review_status,
            "pending",
        )

    def test_rejected_source_blocks_approval(self):

        self.source.verification_status = "rejected"

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_rejection_allowed_for_rejected_source(self):

        self.source.verification_status = "rejected"

        result = self.perform_review(
            decision="rejected",
        )

        self.assertEqual(
            result.review_status,
            "rejected",
        )

    def test_missing_license_blocks_approval(self):

        self.source.license_info = None

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_missing_policy_blocks_approval(self):

        self.source.policy_url = None

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_robots_permission_required(self):

        self.source.robots_allowed = False

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_unconfigured_source_blocked(self):

        self.mock_validate_url.return_value = False

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_empty_fact_text_blocked(self):

        self.fact.fact_text = " "

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_missing_evidence_blocked(self):

        self.fact.evidence_excerpt = " "

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_source_locator_mismatch(self):

        self.fact.source_locator = (
            "https://example.com/another-source"
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_missing_destination_blocked(self):

        self.fact.destination_id = None

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_inactive_destination_blocked(self):

        self.destination.is_active = False

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_coming_soon_destination_allowed(self):

        self.destination.is_playable = False

        result = self.perform_review()

        self.assertEqual(
            result.review_status,
            "approved",
        )

    def test_missing_category_blocked(self):

        self.category = None

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_missing_reviewer_blocked(self):

        self.reviewer = None

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_unverified_reviewer_blocked(self):

        self.reviewer.is_verified = False

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_invalid_decision_blocked(self):

        with self.assertRaises(FactReviewError):

            self.perform_review(
                decision="pending",
            )

        self.db.commit.assert_not_called()

    def test_empty_review_notes_blocked(self):

        with self.assertRaises(FactReviewError):

            self.perform_review(
                notes=" ",
            )

        self.db.commit.assert_not_called()

    def test_nonexistent_fact(self):

        self.fact = None

        with self.assertRaises(FactNotFoundError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_fact_deleted_during_review(self):

        self.fact_result.scalar_one_or_none.return_value = (
            None
        )

        with self.assertRaises(FactNotFoundError):

            self.perform_review()

        self.db.commit.assert_not_called()

    def test_commit_failure_rolls_back(self):

        self.db.commit.side_effect = RuntimeError(
            "Simulated database failure"
        )

        with self.assertRaises(RuntimeError):

            self.perform_review()

        self.db.rollback.assert_called_once()
        self.db.refresh.assert_not_called()

    def test_missing_source(self):

        with self.assertRaises(FactReviewError):

            validate_source_for_approval(None)

    def test_get_existing_fact(self):

        result = get_knowledge_fact(
            db=self.db,
            fact_id=self.fact_id,
        )

        self.assertEqual(
            result.id,
            self.fact_id,
        )

    def test_get_missing_fact(self):

        self.fact = None

        with self.assertRaises(FactNotFoundError):

            get_knowledge_fact(
                db=self.db,
                fact_id=self.fact_id,
            )

    def test_invalid_pagination_limit(self):

        with self.assertRaises(FactReviewError):

            list_knowledge_facts(
                db=self.db,
                limit=101,
            )

    def test_negative_pagination_offset(self):

        with self.assertRaises(FactReviewError):

            list_knowledge_facts(
                db=self.db,
                offset=-1,
            )

    def test_invalid_status_filter(self):

        with self.assertRaises(FactReviewError):

            list_knowledge_facts(
                db=self.db,
                status="invalid",
            )

    def test_empty_fact_listing(self):

        count_result = MagicMock()
        count_result.scalar_one.return_value = 0

        listing_result = MagicMock()

        listing_result.scalars.return_value.all.return_value = (
            []
        )

        self.db.execute.side_effect = [
            count_result,
            listing_result,
        ]

        result = list_knowledge_facts(
            db=self.db,
            limit=10,
            offset=0,
        )

        self.assertEqual(result["total"], 0)
        self.assertEqual(result["items"], [])
        self.assertFalse(result["has_more"])

    def test_pagination_has_more(self):

        count_result = MagicMock()
        count_result.scalar_one.return_value = 2

        listing_result = MagicMock()

        listing_result.scalars.return_value.all.return_value = (
            [self.fact]
        )

        self.db.execute.side_effect = [
            count_result,
            listing_result,
        ]

        result = list_knowledge_facts(
            db=self.db,
            limit=1,
            offset=0,
        )

        self.assertEqual(result["total"], 2)
        self.assertEqual(len(result["items"]), 1)
        self.assertTrue(result["has_more"])

    def test_empty_statistics(self):

        counts_result = MagicMock()
        counts_result.all.return_value = []

        candidates_result = MagicMock()
        candidates_result.all.return_value = []

        self.db.execute.side_effect = [
            counts_result,
            candidates_result,
        ]

        result = get_knowledge_fact_statistics(
            db=self.db,
        )

        self.assertEqual(
            result,
            {
                "total": 0,
                "pending": 0,
                "approved": 0,
                "rejected": 0,
                "eligible_for_storybooks": 0,
            },
        )

    def test_approved_fact_eligible_for_storybooks(self):

        self.fact.review_status = "approved"
        self.fact.reviewed_by = self.reviewer_id
        self.fact.reviewed_at = self.now

        self.fact.review_notes = (
            "Verified supporting evidence."
        )

        counts_result = MagicMock()

        counts_result.all.return_value = [
            ("approved", 1),
        ]

        candidates_result = MagicMock()

        candidates_result.all.return_value = [
            (self.fact, self.source),
        ]

        self.db.execute.side_effect = [
            counts_result,
            candidates_result,
        ]

        result = get_knowledge_fact_statistics(
            db=self.db,
        )

        self.assertEqual(result["approved"], 1)

        self.assertEqual(
            result["eligible_for_storybooks"],
            1,
        )

    def test_revoked_source_excluded_from_eligibility(self):

        self.fact.review_status = "approved"
        self.fact.reviewed_by = self.reviewer_id
        self.fact.reviewed_at = self.now

        self.fact.review_notes = (
            "Previously verified evidence."
        )

        self.source.verification_status = "rejected"

        counts_result = MagicMock()

        counts_result.all.return_value = [
            ("approved", 1),
        ]

        candidates_result = MagicMock()

        candidates_result.all.return_value = [
            (self.fact, self.source),
        ]

        self.db.execute.side_effect = [
            counts_result,
            candidates_result,
        ]

        result = get_knowledge_fact_statistics(
            db=self.db,
        )

        self.assertEqual(result["approved"], 1)

        self.assertEqual(
            result["eligible_for_storybooks"],
            0,
        )


    def test_each_denied_or_unknown_permission_blocks_approval(self):
        for field in PERMISSIONS:
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    setattr(self.source, field, value)
                    self.db.execute.side_effect = [
                        self.source_result, self.fact_result
                    ]
                    with self.assertRaisesRegex(FactReviewError, field):
                        self.perform_review()
                    self.assertEqual(self.fact.review_status, "pending")
                    self.assertIsNone(self.fact.reviewed_by)
                    setattr(self.source, field, True)
        self.db.commit.assert_not_called()

    def test_expired_permission_blocks_approval(self):
        self.source.permission_expires_at = self.now - timedelta(seconds=1)
        with self.assertRaisesRegex(FactReviewError, "expired"):
            self.perform_review()
        self.db.commit.assert_not_called()

    def test_missing_attribution_blocks_approval(self):
        self.source.attribution_text = None
        with self.assertRaises(FactReviewError):
            self.perform_review()
        self.db.commit.assert_not_called()

    def test_missing_permission_review_timestamp_blocks_approval(self):
        self.source.permission_reviewed_at = None
        with self.assertRaises(FactReviewError):
            self.perform_review()
        self.db.commit.assert_not_called()

    def test_rejection_allowed_without_usage_permissions(self):
        self.source.ai_processing_allowed = False
        self.source.permission_expires_at = self.now - timedelta(days=1)
        self.assertEqual(self.perform_review("rejected").review_status, "rejected")

    def test_storybook_eligibility_tracks_each_permission_and_restoration(self):
        self.fact.review_status = "approved"
        self.fact.reviewed_by = self.reviewer_id
        self.fact.reviewed_at = self.now
        self.fact.review_notes = "Verified supporting evidence."

        def statistics():
            counts = MagicMock()
            counts.all.return_value = [("approved", 1)]
            candidates = MagicMock()
            candidates.all.return_value = [(self.fact, self.source)]
            self.db.execute.side_effect = [counts, candidates]
            return get_knowledge_fact_statistics(self.db)

        self.assertEqual(statistics()["eligible_for_storybooks"], 1)
        for field in PERMISSIONS:
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    setattr(self.source, field, value)
                    result = statistics()
                    self.assertEqual(result["approved"], 1)
                    self.assertEqual(result["eligible_for_storybooks"], 0)
                    setattr(self.source, field, True)
                    self.assertEqual(statistics()["eligible_for_storybooks"], 1)

        self.source.permission_expires_at = self.now - timedelta(seconds=1)
        self.assertEqual(statistics()["eligible_for_storybooks"], 0)
        self.source.permission_expires_at = self.now + timedelta(days=30)
        self.assertEqual(statistics()["eligible_for_storybooks"], 1)
        self.db.commit.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
