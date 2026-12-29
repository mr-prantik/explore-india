import unittest
import uuid

from datetime import datetime, timezone

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.models import (
    Parent,
    Destination,
    LearningCategory,
    Storybook,
    StoryVersion,
)


class TestStoryPublicationPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":
            raise RuntimeError(
                "Unsafe integration database."
            )

        print(
            "\nStory publication integration database:",
            database_name,
        )

    def setUp(self):

        self.db = TestSessionLocal()

        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)

        actual_database = self.db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":
            raise RuntimeError(
                "Unexpected database connection."
            )

        self.now = datetime.now(timezone.utc)

        self.admin_id = uuid.uuid4()
        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.storybook_id = uuid.uuid4()

        self.create_test_records()

    def create_test_records(self):

        admin = Parent(
            id=self.admin_id,
            email=f"test-admin-{self.admin_id}@example.com",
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
            name=f"Test Category {self.category_id}",
            slug=f"test-category-{self.category_id}",
            description="Simulated learning category.",
            icon="map",
        )

        self.db.add_all([
            admin,
            destination,
            category,
        ])

        self.db.flush()

        storybook = Storybook(
            id=self.storybook_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            title="Simulated Test Storybook",
            description="Publication lifecycle test.",
            status="draft",
        )

        self.db.add(storybook)
        self.db.flush()

    def create_version(
        self,
        version_number=1,
        age_band="4-6",
        language_code="en",
        status="draft",
        **overrides,
    ):

        values = {
            "id": uuid.uuid4(),
            "storybook_id": self.storybook_id,
            "age_band": age_band,
            "language_code": language_code,
            "version_number": version_number,
            "status": status,
        }

        if status != "draft":

            values["submitted_at"] = self.now

        if status in {
            "approved",
            "rejected",
            "published",
            "withdrawn",
        }:

            values.update({
                "reviewed_by": self.admin_id,
                "reviewed_at": self.now,
                "review_notes": (
                    "Simulated administrator review."
                ),
            })

        if status in {
            "published",
            "withdrawn",
        }:

            values.update({
                "published_by": self.admin_id,
                "published_at": self.now,
            })

        if status == "withdrawn":

            values.update({
                "withdrawn_by": self.admin_id,
                "withdrawn_at": self.now,
                "withdrawal_reason": (
                    "Simulated story withdrawal."
                ),
            })

        values.update(overrides)

        version = StoryVersion(**values)

        self.db.add(version)
        self.db.flush()

        return version

    def assert_constraint_violation(
        self,
        constraint_name,
        **version_values,
    ):

        with self.assertRaises(IntegrityError) as ctx:

            with self.db.begin_nested():

                self.create_version(
                    **version_values,
                )

        actual_constraint = (
            ctx.exception.orig.diag.constraint_name
        )

        self.assertEqual(
            actual_constraint,
            constraint_name,
        )

    def count_versions(self, status=None):

        query = select(
            func.count(StoryVersion.id)
        ).where(
            StoryVersion.storybook_id
            == self.storybook_id
        )

        if status is not None:

            query = query.where(
                StoryVersion.status == status
            )

        return self.db.execute(
            query
        ).scalar_one()

    # --------------------------------------
    # Valid lifecycle states
    # --------------------------------------

    def test_valid_draft(self):

        version = self.create_version()

        self.assertEqual(
            version.status,
            "draft",
        )

        self.assertIsNone(version.submitted_at)
        self.assertIsNone(version.reviewed_at)
        self.assertIsNone(version.published_at)

    def test_valid_pending_review(self):

        version = self.create_version(
            status="pending_review",
        )

        self.assertEqual(
            version.status,
            "pending_review",
        )

        self.assertIsNotNone(
            version.submitted_at
        )

    def test_valid_approved_version(self):

        version = self.create_version(
            status="approved",
        )

        self.assertEqual(
            version.status,
            "approved",
        )

        self.assertEqual(
            version.reviewed_by,
            self.admin_id,
        )

        self.assertIsNotNone(
            version.reviewed_at
        )

    def test_valid_rejected_version(self):

        version = self.create_version(
            status="rejected",
        )

        self.assertEqual(
            version.status,
            "rejected",
        )

        self.assertIsNotNone(
            version.review_notes
        )

    def test_valid_published_version(self):

        version = self.create_version(
            status="published",
        )

        self.assertEqual(
            version.status,
            "published",
        )

        self.assertEqual(
            version.published_by,
            self.admin_id,
        )

        self.assertIsNotNone(
            version.published_at
        )

    def test_valid_withdrawn_version(self):

        version = self.create_version(
            status="withdrawn",
        )

        self.assertEqual(
            version.status,
            "withdrawn",
        )

        self.assertIsNotNone(
            version.withdrawn_at
        )

        self.assertTrue(
            version.withdrawal_reason
        )

    # --------------------------------------
    # Status and audit constraints
    # --------------------------------------

    def test_invalid_status_rejected(self):

        self.assert_constraint_violation(
            "check_story_version_status",
            status="invalid_status",
        )

    def test_missing_submission_timestamp(self):

        self.assert_constraint_violation(
            "check_story_version_submission",
            status="pending_review",
            submitted_at=None,
        )

    def test_missing_review_timestamp(self):

        self.assert_constraint_violation(
            "check_story_version_review",
            status="approved",
            reviewed_at=None,
        )

    def test_missing_review_notes(self):

        self.assert_constraint_violation(
            "check_story_version_review",
            status="approved",
            review_notes=None,
        )

    def test_blank_review_notes(self):

        self.assert_constraint_violation(
            "check_story_version_review",
            status="approved",
            review_notes="   ",
        )

    def test_missing_publication_timestamp(self):

        self.assert_constraint_violation(
            "check_story_version_publication",
            status="published",
            published_at=None,
        )

    def test_missing_withdrawal_timestamp(self):

        self.assert_constraint_violation(
            "check_story_version_withdrawal",
            status="withdrawn",
            withdrawn_at=None,
        )

    def test_missing_withdrawal_reason(self):

        self.assert_constraint_violation(
            "check_story_version_withdrawal",
            status="withdrawn",
            withdrawal_reason=None,
        )

    def test_blank_withdrawal_reason(self):

        self.assert_constraint_violation(
            "check_story_version_withdrawal",
            status="withdrawn",
            withdrawal_reason="   ",
        )

    # --------------------------------------
    # Foreign-key constraints
    # --------------------------------------

    def test_invalid_reviewer_reference(self):

        self.assert_constraint_violation(
            "fk_story_version_reviewed_by",
            status="approved",
            reviewed_by=uuid.uuid4(),
        )

    def test_invalid_publisher_reference(self):

        self.assert_constraint_violation(
            "fk_story_version_published_by",
            status="published",
            published_by=uuid.uuid4(),
        )

    def test_invalid_withdrawal_account(self):

        self.assert_constraint_violation(
            "fk_story_version_withdrawn_by",
            status="withdrawn",
            withdrawn_by=uuid.uuid4(),
        )

    # --------------------------------------
    # Version and publication uniqueness
    # --------------------------------------

    def test_duplicate_version_number_blocked(self):

        self.create_version(
            version_number=1,
        )

        self.assert_constraint_violation(
            "uq_story_version_age_language",
            version_number=1,
        )

    def test_duplicate_publication_blocked(self):

        self.create_version(
            version_number=1,
            status="published",
        )

        self.assert_constraint_violation(
            "uq_published_story_version",
            version_number=2,
            status="published",
        )

        self.assertEqual(
            self.count_versions("published"),
            1,
        )

    def test_multiple_draft_versions_allowed(self):

        self.create_version(
            version_number=1,
            status="draft",
        )

        self.create_version(
            version_number=2,
            status="draft",
        )

        self.assertEqual(
            self.count_versions("draft"),
            2,
        )

    def test_draft_and_published_can_coexist(self):

        self.create_version(
            version_number=1,
            status="published",
        )

        self.create_version(
            version_number=2,
            status="draft",
        )

        self.assertEqual(
            self.count_versions("published"),
            1,
        )

        self.assertEqual(
            self.count_versions("draft"),
            1,
        )

    def test_different_age_bands_can_be_published(self):

        for age_band in ("4-6", "7-8", "9-10"):

            self.create_version(
                age_band=age_band,
                status="published",
            )

        self.assertEqual(
            self.count_versions("published"),
            3,
        )

    def test_different_languages_can_be_published(self):

        self.create_version(
            language_code="en",
            status="published",
        )

        self.create_version(
            language_code="hi",
            status="published",
        )

        self.assertEqual(
            self.count_versions("published"),
            2,
        )

    def test_withdrawal_allows_new_publication(self):

        previous = self.create_version(
            version_number=1,
            status="published",
        )

        previous.status = "withdrawn"

        previous.withdrawn_at = self.now
        previous.withdrawn_by = self.admin_id

        previous.withdrawal_reason = (
            "Replaced by an updated story version."
        )

        self.db.flush()

        self.create_version(
            version_number=2,
            status="published",
        )

        self.assertEqual(
            self.count_versions("published"),
            1,
        )

        self.assertEqual(
            self.count_versions("withdrawn"),
            1,
        )

    # --------------------------------------
    # Existing age and version constraints
    # --------------------------------------

    def test_invalid_age_band_blocked(self):

        self.assert_constraint_violation(
            "check_story_version_age_band",
            age_band="11-15",
        )

    def test_invalid_version_number_blocked(self):

        self.assert_constraint_violation(
            "check_story_version_number",
            version_number=0,
        )

    # --------------------------------------
    # Audit preservation and rollback
    # --------------------------------------

    def test_deleted_administrator_preserves_audit(self):

        version = self.create_version(
            status="withdrawn",
        )

        version_id = version.id

        original_review_notes = version.review_notes

        original_withdrawal_reason = (
            version.withdrawal_reason
        )

        self.db.execute(
            delete(Parent)
            .where(
                Parent.id == self.admin_id
            )
            .execution_options(
                synchronize_session=False
            )
        )

        self.db.expire_all()

        stored = self.db.get(
            StoryVersion,
            version_id,
        )

        self.assertIsNotNone(stored)

        self.assertIsNone(stored.reviewed_by)
        self.assertIsNone(stored.published_by)
        self.assertIsNone(stored.withdrawn_by)

        self.assertIsNotNone(stored.reviewed_at)
        self.assertIsNotNone(stored.published_at)
        self.assertIsNotNone(stored.withdrawn_at)

        self.assertEqual(
            stored.review_notes,
            original_review_notes,
        )

        self.assertEqual(
            stored.withdrawal_reason,
            original_withdrawal_reason,
        )

        self.assertEqual(
            stored.status,
            "withdrawn",
        )

    def test_transaction_rollback(self):

        self.create_version(
            status="published",
        )

        self.assertEqual(
            self.count_versions(),
            1,
        )

        self.db.rollback()

        with TestSessionLocal() as verification_db:

            count = verification_db.execute(
                select(func.count(StoryVersion.id))
                .where(
                    StoryVersion.storybook_id
                    == self.storybook_id
                )
            ).scalar_one()

            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)