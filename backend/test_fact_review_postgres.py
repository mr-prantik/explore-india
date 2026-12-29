import unittest
import uuid

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import patch

from sqlalchemy import delete, text

from app.test_database import (
    TestSessionLocal,
    test_engine,
    verify_test_database,
)

from app.models.parent import Parent
from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource
from app.models.knowledge_fact import KnowledgeFact

from app.services.fact_review import (
    FactNotFoundError,
    FactReviewError,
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


class TestFactReviewPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe integration database."
            )

        print(
            "\nIntegration database:",
            database_name,
        )

    def setUp(self):

        self.parent_id = uuid.uuid4()
        self.second_parent_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.source_id = uuid.uuid4()
        self.fact_id = uuid.uuid4()

        self.fact_ids = [self.fact_id]

        self.source_url = (
            "https://example.com/test-source"
        )

        self.now = datetime.now(timezone.utc)

        self.addCleanup(
            self.cleanup_records
        )

        self.url_patcher = patch(
            "app.services.fact_review.validate_source_url",
            return_value=True,
        )

        self.url_patcher.start()

        self.addCleanup(
            self.url_patcher.stop
        )

        with TestSessionLocal() as db:

            parent = Parent(
                id=self.parent_id,
                email=f"reviewer-{self.parent_id}@example.com",
                password_hash="test-only-unused-password-hash",
                is_verified=True,
            )

            second_parent = Parent(
                id=self.second_parent_id,
                email=(
                    f"reviewer-{self.second_parent_id}"
                    "@example.com"
                ),
                password_hash="test-only-unused-password-hash",
                is_verified=True,
            )

            destination = Destination(
                id=self.destination_id,
                name=f"Test Destination {self.destination_id}",
                slug=f"test-destination-{self.destination_id}",
                destination_type="state",
                is_active=True,
                is_playable=True,
            )

            category = LearningCategory(
                id=self.category_id,
                name=f"Test Geography {self.category_id}",
                slug=f"test-geography-{self.category_id}",
                description="Integration test category.",
                icon="map",
            )

            db.add_all([
                parent,
                second_parent,
                destination,
                category,
            ])

            db.flush()

            source = KnowledgeSource(
                id=self.source_id,
                publisher="Simulated Test Publisher",
                source_title="Simulated Test Source",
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
                license_info="Simulated test permission.",
                policy_url="https://example.com/policy",
                robots_allowed=True,
                robots_checked_at=self.now,
                reviewed_by=self.parent_id,
                reviewed_at=self.now,
                review_notes="Simulated source review.",
            )

            db.add(source)

            db.flush()

            fact = KnowledgeFact(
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
            )

            db.add(fact)

            db.commit()

    def cleanup_records(self):

        with TestSessionLocal() as db:

            db.execute(
                delete(KnowledgeFact).where(
                    KnowledgeFact.id.in_(self.fact_ids)
                )
            )

            db.execute(
                delete(KnowledgeSource).where(
                    KnowledgeSource.id == self.source_id
                )
            )

            db.execute(
                delete(Destination).where(
                    Destination.id == self.destination_id
                )
            )

            db.execute(
                delete(LearningCategory).where(
                    LearningCategory.id == self.category_id
                )
            )

            db.execute(
                delete(Parent).where(
                    Parent.id.in_([
                        self.parent_id,
                        self.second_parent_id,
                    ])
                )
            )

            db.commit()

    def perform_review(
        self,
        decision="approved",
        reviewer_id=None,
        notes="Verified supporting test evidence.",
    ):

        with TestSessionLocal() as db:

            fact = review_knowledge_fact(
                db=db,
                fact_id=self.fact_id,
                decision=decision,
                review_notes=notes,
                reviewed_by=(
                    reviewer_id or self.parent_id
                ),
            )

            return fact.review_status

    def read_fact(self):

        with TestSessionLocal() as db:

            fact = db.get(
                KnowledgeFact,
                self.fact_id,
            )

            db.expunge(fact)

            return fact

    def update_source(self, **changes):

        with TestSessionLocal() as db:

            source = db.get(
                KnowledgeSource,
                self.source_id,
            )

            for key, value in changes.items():

                setattr(source, key, value)

            db.commit()

    def update_fact(self, **changes):

        with TestSessionLocal() as db:

            fact = db.get(
                KnowledgeFact,
                self.fact_id,
            )

            for key, value in changes.items():

                setattr(fact, key, value)

            db.commit()

    def create_additional_fact(self):

        fact_id = uuid.uuid4()

        self.fact_ids.append(fact_id)

        with TestSessionLocal() as db:

            fact = KnowledgeFact(
                id=fact_id,
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text="Additional simulated fact.",
                evidence_excerpt=(
                    "Additional simulated fact."
                ),
                source_locator=self.source_url,
                review_status="pending",
            )

            db.add(fact)

            db.commit()

        return fact_id

    def test_actual_fact_approval(self):

        self.assertEqual(
            self.perform_review(),
            "approved",
        )

        fact = self.read_fact()

        self.assertEqual(
            fact.review_status,
            "approved",
        )

    def test_actual_fact_rejection(self):

        self.perform_review(
            decision="rejected",
        )

        fact = self.read_fact()

        self.assertEqual(
            fact.review_status,
            "rejected",
        )

    def test_persisted_reviewer_audit_fields(self):

        self.perform_review()

        fact = self.read_fact()

        self.assertEqual(
            fact.reviewed_by,
            self.parent_id,
        )

        self.assertIsNotNone(
            fact.reviewed_at
        )

        self.assertIsNotNone(
            fact.reviewed_at.tzinfo
        )

        self.assertEqual(
            fact.review_notes,
            "Verified supporting test evidence.",
        )

    def test_reject_previously_approved_fact(self):

        self.perform_review()

        self.perform_review(
            decision="rejected",
            reviewer_id=self.second_parent_id,
            notes="Second reviewer rejected the fact.",
        )

        fact = self.read_fact()

        self.assertEqual(
            fact.review_status,
            "rejected",
        )

        self.assertEqual(
            fact.reviewed_by,
            self.second_parent_id,
        )

        self.assertEqual(
            fact.review_notes,
            "Second reviewer rejected the fact.",
        )

    def test_reapprove_rejected_fact(self):

        self.perform_review(
            decision="rejected",
        )

        self.perform_review(
            decision="approved",
        )

        self.assertEqual(
            self.read_fact().review_status,
            "approved",
        )

    def test_pending_source_blocks_approval(self):

        self.update_source(
            verification_status="pending",
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_rejected_source_blocks_approval(self):

        self.update_source(
            verification_status="rejected",
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_rejection_allowed_after_source_revocation(self):

        self.perform_review()

        self.update_source(
            verification_status="rejected",
        )

        self.perform_review(
            decision="rejected",
        )

        self.assertEqual(
            self.read_fact().review_status,
            "rejected",
        )

    def test_missing_evidence_blocks_approval(self):

        self.update_fact(
            evidence_excerpt=" ",
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_missing_license_blocks_approval(self):

        self.update_source(
            license_info=None,
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_source_reference_mismatch(self):

        self.update_fact(
            source_locator="https://example.com/wrong",
        )

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_inactive_destination_blocks_approval(self):

        with TestSessionLocal() as db:

            destination = db.get(
                Destination,
                self.destination_id,
            )

            destination.is_active = False

            db.commit()

        with self.assertRaises(FactReviewError):

            self.perform_review()

        self.assertEqual(
            self.read_fact().review_status,
            "pending",
        )

    def test_actual_status_filter(self):

        self.perform_review()

        self.create_additional_fact()

        with TestSessionLocal() as db:

            approved = list_knowledge_facts(
                db=db,
                knowledge_source_id=self.source_id,
                status="approved",
            )

            pending = list_knowledge_facts(
                db=db,
                knowledge_source_id=self.source_id,
                status="pending",
            )

            self.assertEqual(
                approved["total"],
                1,
            )

            self.assertEqual(
                pending["total"],
                1,
            )

            self.assertEqual(
                approved["items"][0].id,
                self.fact_id,
            )

    def test_combined_filters(self):

        with TestSessionLocal() as db:

            result = list_knowledge_facts(
                db=db,
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                status="pending",
            )

            self.assertEqual(
                result["total"],
                1,
            )

            self.assertEqual(
                result["items"][0].id,
                self.fact_id,
            )

    def test_actual_pagination(self):

        self.create_additional_fact()

        with TestSessionLocal() as db:

            first_page = list_knowledge_facts(
                db=db,
                knowledge_source_id=self.source_id,
                limit=1,
                offset=0,
            )

            second_page = list_knowledge_facts(
                db=db,
                knowledge_source_id=self.source_id,
                limit=1,
                offset=1,
            )

            self.assertEqual(
                first_page["total"],
                2,
            )

            self.assertTrue(
                first_page["has_more"]
            )

            self.assertFalse(
                second_page["has_more"]
            )

            self.assertNotEqual(
                first_page["items"][0].id,
                second_page["items"][0].id,
            )

    def test_nonexistent_fact(self):

        with TestSessionLocal() as db:

            with self.assertRaises(FactNotFoundError):

                get_knowledge_fact(
                    db=db,
                    fact_id=uuid.uuid4(),
                )

    def test_actual_storybook_eligibility(self):

        with TestSessionLocal() as db:

            before = get_knowledge_fact_statistics(
                db=db,
            )

        self.perform_review()

        with TestSessionLocal() as db:

            after = get_knowledge_fact_statistics(
                db=db,
            )

        self.assertEqual(
            after["approved"],
            before["approved"] + 1,
        )

        self.assertEqual(
            after["eligible_for_storybooks"],
            before["eligible_for_storybooks"] + 1,
        )

    def test_revoked_source_removes_eligibility(self):

        self.perform_review()

        with TestSessionLocal() as db:

            before = get_knowledge_fact_statistics(
                db=db,
            )

        self.update_source(
            verification_status="rejected",
        )

        with TestSessionLocal() as db:

            after = get_knowledge_fact_statistics(
                db=db,
            )

        self.assertEqual(
            after["approved"],
            before["approved"],
        )

        self.assertEqual(
            after["eligible_for_storybooks"],
            before["eligible_for_storybooks"] - 1,
        )

    def test_failed_review_preserves_previous_audit(self):

        self.perform_review()

        before = self.read_fact()

        self.update_source(
            verification_status="rejected",
        )

        with self.assertRaises(FactReviewError):

            self.perform_review(
                reviewer_id=self.second_parent_id,
                notes="Attempted second approval.",
            )

        after = self.read_fact()

        self.assertEqual(
            after.review_status,
            before.review_status,
        )

        self.assertEqual(
            after.reviewed_by,
            before.reviewed_by,
        )

        self.assertEqual(
            after.reviewed_at,
            before.reviewed_at,
        )

        self.assertEqual(
            after.review_notes,
            before.review_notes,
        )

    def test_deleted_reviewer_preserves_fact(self):

        self.perform_review(
            reviewer_id=self.second_parent_id,
        )

        with TestSessionLocal() as db:

            db.execute(
                delete(Parent).where(
                    Parent.id == self.second_parent_id
                )
            )

            db.commit()

        fact = self.read_fact()

        self.assertIsNone(
            fact.reviewed_by
        )

        self.assertEqual(
            fact.review_status,
            "approved",
        )

        self.assertIsNotNone(
            fact.reviewed_at
        )

    def test_concurrent_fact_reviews(self):

        barrier = Barrier(2)

        def worker(decision, reviewer_id, notes):

            with TestSessionLocal() as db:

                db.execute(
                    text(
                        "SET LOCAL lock_timeout = '10s'"
                    )
                )

                barrier.wait(timeout=10)

                review_knowledge_fact(
                    db=db,
                    fact_id=self.fact_id,
                    decision=decision,
                    review_notes=notes,
                    reviewed_by=reviewer_id,
                )

                return True

        approval_notes = (
            "Concurrent reviewer approved the fact."
        )

        rejection_notes = (
            "Concurrent reviewer rejected the fact."
        )

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            approval = executor.submit(
                worker,
                "approved",
                self.parent_id,
                approval_notes,
            )

            rejection = executor.submit(
                worker,
                "rejected",
                self.second_parent_id,
                rejection_notes,
            )

            self.assertTrue(
                approval.result(timeout=30)
            )

            self.assertTrue(
                rejection.result(timeout=30)
            )

        fact = self.read_fact()

        self.assertIn(
            fact.review_status,
            ["approved", "rejected"],
        )

        if fact.review_status == "approved":

            self.assertEqual(
                fact.reviewed_by,
                self.parent_id,
            )

            self.assertEqual(
                fact.review_notes,
                approval_notes,
            )

        else:

            self.assertEqual(
                fact.reviewed_by,
                self.second_parent_id,
            )

            self.assertEqual(
                fact.review_notes,
                rejection_notes,
            )

        self.assertIsNotNone(
            fact.reviewed_at
        )


    def test_each_denied_or_unknown_permission_blocks_approval(self):
        for field in PERMISSIONS:
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    self.update_source(**{field: value})
                    with self.assertRaisesRegex(FactReviewError, field):
                        self.perform_review()
                    fact = self.read_fact()
                    self.assertEqual(fact.review_status, "pending")
                    self.assertIsNone(fact.reviewed_by)
                    self.update_source(**{field: True})

    def test_expired_permission_blocks_approval(self):
        self.update_source(
            permission_expires_at=self.now - timedelta(seconds=1)
        )
        with self.assertRaisesRegex(FactReviewError, "expired"):
            self.perform_review()
        self.assertEqual(self.read_fact().review_status, "pending")

    def test_missing_attribution_blocks_approval(self):
        self.update_source(attribution_text=None)
        with self.assertRaises(FactReviewError):
            self.perform_review()
        self.assertEqual(self.read_fact().review_status, "pending")

    def test_rejection_allowed_after_permission_denial(self):
        self.perform_review()
        self.update_source(commercial_use_allowed=False)
        self.assertEqual(self.perform_review("rejected"), "rejected")

    def test_eligibility_removal_and_restoration_preserve_review_audit(self):
        self.perform_review()
        original = self.read_fact()

        def statistics():
            with TestSessionLocal() as db:
                return get_knowledge_fact_statistics(db)

        before = statistics()
        for field in PERMISSIONS:
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    self.update_source(**{field: value})
                    after = statistics()
                    self.assertEqual(after["approved"], before["approved"])
                    self.assertEqual(
                        after["eligible_for_storybooks"],
                        before["eligible_for_storybooks"] - 1,
                    )
                    self.update_source(**{field: True})
                    self.assertEqual(
                        statistics()["eligible_for_storybooks"],
                        before["eligible_for_storybooks"],
                    )

        self.update_source(
            permission_expires_at=self.now - timedelta(seconds=1)
        )
        blocked = statistics()
        self.assertEqual(blocked["approved"], before["approved"])
        self.assertEqual(
            blocked["eligible_for_storybooks"],
            before["eligible_for_storybooks"] - 1,
        )
        self.update_source(
            permission_expires_at=self.now + timedelta(days=30)
        )
        self.assertEqual(
            statistics()["eligible_for_storybooks"],
            before["eligible_for_storybooks"],
        )
        final = self.read_fact()
        self.assertEqual(final.review_status, original.review_status)
        self.assertEqual(final.reviewed_by, original.reviewed_by)
        self.assertEqual(final.reviewed_at, original.reviewed_at)
        self.assertEqual(final.review_notes, original.review_notes)

    def test_statistics_refresh_cached_source_permissions(self):
        self.perform_review()
        with TestSessionLocal() as db:
            cached_source = db.get(KnowledgeSource, self.source_id)
            self.assertTrue(cached_source.commercial_use_allowed)
            before = get_knowledge_fact_statistics(db)
            self.update_source(commercial_use_allowed=False)
            # PostgreSQL's default READ COMMITTED isolation sees the change.
            after = get_knowledge_fact_statistics(db)
            self.assertEqual(after["approved"], before["approved"])
            self.assertEqual(
                after["eligible_for_storybooks"],
                before["eligible_for_storybooks"] - 1,
            )


if __name__ == "__main__":

    try:

        unittest.main(verbosity=2)

    finally:

        test_engine.dispose()
