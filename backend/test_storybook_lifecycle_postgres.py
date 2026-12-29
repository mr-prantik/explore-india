import unittest
import uuid

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

import test_storybook_persistence_postgres as persistence_tests

from app.models import (
    Parent,
    KnowledgeSource,
    Storybook,
    StoryVersion,
    StoryPage,
    StorySource,
)

from app.services import storybook_lifecycle as lifecycle

from app.services.storybook_lifecycle import (
    StorybookLifecycleError,
    StorybookAdministratorError,
    submit_storybook_for_review,
    review_storybook_version,
    publish_storybook_version,
    withdraw_storybook_version,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


MODULE = "app.services.storybook_lifecycle"


class TestStorybookLifecyclePostgres(
    persistence_tests.TestStorybookPersistencePostgres
):

    def setUp(self):

        super().setUp()

        self.administrator_id = self.reviewer_id

        administrator = self.db.get(
            Parent,
            self.administrator_id,
        )

        self.assertIsNotNone(administrator)

        self.assertTrue(
            administrator.is_verified
        )

        self.admin_settings_patch = patch(
            f"{MODULE}.settings",
            SimpleNamespace(
                ADMIN_EMAILS=administrator.email
            ),
        )

        self.mock_lifecycle_settings = (
            self.admin_settings_patch.start()
        )

        self.addCleanup(
            self.admin_settings_patch.stop
        )

        self.review_notes = (
            "Storybook reviewed for factual accuracy, "
            "educational suitability, supporting "
            "evidence and child safety."
        )

        self.withdrawal_reason = (
            "Storybook withdrawn following "
            "an administrator review."
        )

    # ==================================================
    # TEST HELPERS
    # ==================================================

    def create_draft(
        self,
        include_illustrations=True,
    ):

        result = self.persist()

        version_id = uuid.UUID(
            result["story_version_id"]
        )

        if include_illustrations:

            self.add_test_illustrations(
                version_id
            )

        return version_id

    def add_test_illustrations(
        self,
        version_id,
    ):

        pages = self.db.execute(
            select(StoryPage)
            .where(
                StoryPage.story_version_id
                == version_id
            )
        ).scalars().all()

        self.assertGreater(
            len(pages),
            0,
        )

        for page in pages:

            page.illustration_url = (
                "https://example.com/test-assets/"
                f"{version_id}/"
                f"page-{page.page_number}.png"
            )

        self.db.commit()

    def get_version(
        self,
        version_id,
    ):

        version = self.db.get(
            StoryVersion,
            version_id,
            populate_existing=True,
        )

        self.assertIsNotNone(version)

        return version

    def get_storybook(
        self,
        storybook_id,
    ):

        storybook = self.db.get(
            Storybook,
            storybook_id,
            populate_existing=True,
        )

        self.assertIsNotNone(storybook)

        return storybook

    def get_version_source_id(
        self,
        version_id,
    ):

        source_id = self.db.execute(
            select(
                StorySource.knowledge_source_id
            )
            .where(
                StorySource.story_version_id
                == version_id
            )
            .limit(1)
        ).scalar_one()

        return source_id

    def modify_source(
        self,
        version_id,
        **changes,
    ):

        source_id = self.get_version_source_id(
            version_id
        )

        self.db.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.id == source_id
            )
            .values(**changes)
        )

        self.db.commit()

        self.db.expire_all()

    def submit_version(
        self,
        version_id,
    ):

        return submit_storybook_for_review(
            db=self.db,
            story_version_id=version_id,
            administrator_id=self.administrator_id,
        )

    def approve_version(
        self,
        version_id,
    ):

        return review_storybook_version(
            db=self.db,
            story_version_id=version_id,
            administrator_id=self.administrator_id,
            decision="approved",
            review_notes=self.review_notes,
        )

    def reject_version(
        self,
        version_id,
    ):

        return review_storybook_version(
            db=self.db,
            story_version_id=version_id,
            administrator_id=self.administrator_id,
            decision="rejected",
            review_notes=self.review_notes,
        )

    def publish_version(
        self,
        version_id,
    ):

        return publish_storybook_version(
            db=self.db,
            story_version_id=version_id,
            administrator_id=self.administrator_id,
        )

    def withdraw_version(
        self,
        version_id,
    ):

        return withdraw_storybook_version(
            db=self.db,
            story_version_id=version_id,
            administrator_id=self.administrator_id,
            withdrawal_reason=self.withdrawal_reason,
        )

    def create_approved_version(self):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.approve_version(version_id)

        return version_id

    def create_published_version(self):

        version_id = self.create_approved_version()

        self.publish_version(version_id)

        return version_id

    def get_published_versions(
        self,
        storybook_id,
        age_band="4-6",
        language_code="en",
    ):

        return self.db.execute(
            select(StoryVersion)
            .where(
                StoryVersion.storybook_id
                == storybook_id,

                StoryVersion.age_band
                == age_band,

                StoryVersion.language_code
                == language_code,

                StoryVersion.status
                == "published",
            )
            .execution_options(
                populate_existing=True
            )
        ).scalars().all()

    # ==================================================
    # SUBMISSION AND APPROVAL
    # ==================================================

    def test_lifecycle_actual_submission(self):

        version_id = self.create_draft()

        result = self.submit_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            result["status"],
            "pending_review",
        )

        self.assertEqual(
            version.status,
            "pending_review",
        )

        self.assertIsNotNone(
            version.submitted_at
        )

        self.assertIsNone(
            version.reviewed_at
        )

        self.assertIsNone(
            version.published_at
        )

    def test_lifecycle_actual_approval(self):

        version_id = self.create_approved_version()

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "approved",
        )

        self.assertEqual(
            version.reviewed_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            version.reviewed_at
        )

        self.assertEqual(
            version.review_notes,
            self.review_notes,
        )

        self.assertIsNotNone(
            version.submitted_at
        )

        self.assertIsNone(
            version.published_at
        )

    def test_lifecycle_missing_illustrations_blocks_approval(
        self,
    ):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        self.submit_version(version_id)

        with self.assertRaises((
            StorybookReadinessError,
            StorybookValidationError,
        )):

            self.approve_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "pending_review",
        )

        self.assertIsNone(
            version.reviewed_at
        )

    def test_lifecycle_draft_cannot_directly_publish(
        self,
    ):

        version_id = self.create_draft()

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "draft",
        )

    # ==================================================
    # REJECTION
    # ==================================================

    def test_lifecycle_actual_rejection(self):

        version_id = self.create_draft()

        self.submit_version(version_id)

        result = self.reject_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            result["status"],
            "rejected",
        )

        self.assertEqual(
            version.status,
            "rejected",
        )

        self.assertEqual(
            version.reviewed_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            version.reviewed_at
        )

    def test_lifecycle_rejected_version_cannot_publish(
        self,
    ):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.reject_version(version_id)

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "rejected",
        )

    # ==================================================
    # PUBLICATION AND WITHDRAWAL
    # ==================================================

    def test_lifecycle_actual_publication(self):

        version_id = self.create_published_version()

        version = self.get_version(version_id)

        storybook = self.get_storybook(
            version.storybook_id
        )

        self.assertEqual(
            version.status,
            "published",
        )

        self.assertEqual(
            storybook.status,
            "published",
        )

        self.assertEqual(
            version.published_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            version.published_at
        )

        self.assertIsNotNone(
            version.reviewed_at
        )

    def test_lifecycle_actual_withdrawal(self):

        version_id = self.create_published_version()

        version = self.get_version(version_id)

        original_published_at = (
            version.published_at
        )

        self.withdraw_version(version_id)

        version = self.get_version(version_id)

        storybook = self.get_storybook(
            version.storybook_id
        )

        self.assertEqual(
            version.status,
            "withdrawn",
        )

        self.assertEqual(
            storybook.status,
            "draft",
        )

        self.assertEqual(
            version.withdrawn_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            version.withdrawn_at
        )

        self.assertEqual(
            version.withdrawal_reason,
            self.withdrawal_reason,
        )

        self.assertEqual(
            version.published_at,
            original_published_at,
        )

    def test_lifecycle_withdrawn_version_cannot_republish(
        self,
    ):

        version_id = self.create_published_version()

        self.withdraw_version(version_id)

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "withdrawn",
        )

    # ==================================================
    # SOURCE PERMISSIONS
    # ==================================================

    def test_lifecycle_revoked_source_blocks_approval(
        self,
    ):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.modify_source(
            version_id,
            verification_status="rejected",
        )

        with self.assertRaises((
            StorybookReadinessError,
            StorybookValidationError,
        )):

            self.approve_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "pending_review",
        )

    def test_lifecycle_revoked_source_blocks_publication(
        self,
    ):

        version_id = self.create_approved_version()

        self.modify_source(
            version_id,
            commercial_use_allowed=False,
        )

        with self.assertRaises((
            StorybookReadinessError,
            StorybookValidationError,
        )):

            self.publish_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "approved",
        )

        self.assertIsNone(
            version.published_at
        )

    def test_lifecycle_expired_permissions_block_publication(
        self,
    ):

        version_id = self.create_approved_version()

        self.modify_source(
            version_id,
            permission_expires_at=(
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ),
        )

        with self.assertRaises((
            StorybookReadinessError,
            StorybookValidationError,
        )):

            self.publish_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "approved",
        )

    def test_lifecycle_rejection_allowed_after_source_revocation(
        self,
    ):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.modify_source(
            version_id,
            verification_status="rejected",
        )

        self.reject_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "rejected",
        )

    def test_lifecycle_withdrawal_allowed_after_source_revocation(
        self,
    ):

        version_id = self.create_published_version()

        self.modify_source(
            version_id,
            verification_status="rejected",
        )

        self.withdraw_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "withdrawn",
        )

    # ==================================================
    # AUTOMATIC VERSION REPLACEMENT
    # ==================================================

    def test_lifecycle_automatic_version_replacement(
        self,
    ):

        first_id = self.create_published_version()

        second_id = self.create_approved_version()

        result = self.publish_version(second_id)

        first = self.get_version(first_id)

        second = self.get_version(second_id)

        self.assertEqual(
            first.status,
            "withdrawn",
        )

        self.assertEqual(
            second.status,
            "published",
        )

        self.assertEqual(
            first.withdrawn_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            first.withdrawn_at
        )

        self.assertEqual(
            result["replaced_version_id"],
            str(first_id),
        )

        published = self.get_published_versions(
            second.storybook_id,
            second.age_band,
            second.language_code,
        )

        self.assertEqual(
            len(published),
            1,
        )

        self.assertEqual(
            published[0].id,
            second_id,
        )

    def test_lifecycle_failed_replacement_preserves_previous_version(
        self,
    ):

        first_id = self.create_published_version()

        second_id = self.create_approved_version()

        real_refresh = (
            lifecycle.refresh_storybook_status
        )

        def fail_after_flush(db, storybook):

            # Execute the real update and flush
            # before simulating a transaction failure.

            real_refresh(db, storybook)

            raise RuntimeError(
                "Simulated publication transaction failure."
            )

        with patch(
            f"{MODULE}.refresh_storybook_status",
            side_effect=fail_after_flush,
        ):

            with self.assertRaises(RuntimeError):

                self.publish_version(second_id)

        # Verify persisted state using a fresh session.

        with TestSessionLocal() as verification_db:

            first = verification_db.get(
                StoryVersion,
                first_id,
            )

            second = verification_db.get(
                StoryVersion,
                second_id,
            )

            self.assertEqual(
                first.status,
                "published",
            )

            self.assertIsNone(
                first.withdrawn_at
            )

            self.assertEqual(
                second.status,
                "approved",
            )

            self.assertIsNone(
                second.published_at
            )

    # ==================================================
    # ADMINISTRATOR AUTHORIZATION
    # ==================================================

    def test_lifecycle_revoked_administrator_blocked(
        self,
    ):

        version_id = self.create_draft()

        self.mock_lifecycle_settings.ADMIN_EMAILS = (
            "another-admin@example.com"
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.submit_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "draft",
        )

    def test_lifecycle_nonexistent_administrator_blocked(
        self,
    ):

        version_id = self.create_draft()

        with self.assertRaises(
            StorybookAdministratorError
        ):

            submit_storybook_for_review(
                db=self.db,
                story_version_id=version_id,
                administrator_id=uuid.uuid4(),
            )

        self.assertEqual(
            self.get_version(version_id).status,
            "draft",
        )

    # ==================================================
    # PUBLICATION DATABASE CONSTRAINT
    # ==================================================

    def test_lifecycle_database_prevents_multiple_publications(
        self,
    ):

        first_id = self.create_published_version()

        second_id = self.create_approved_version()

        second = self.get_version(second_id)

        # Deliberately bypass the lifecycle service
        # to test the PostgreSQL unique index itself.

        second.status = "published"

        second.published_by = (
            self.administrator_id
        )

        second.published_at = (
            datetime.now(timezone.utc)
        )

        with self.assertRaises(IntegrityError):

            self.db.commit()

        self.db.rollback()

        self.assertEqual(
            self.get_version(first_id).status,
            "published",
        )

        self.assertEqual(
            self.get_version(second_id).status,
            "approved",
        )

    # ==================================================
    # AGE BAND AND LANGUAGE ISOLATION
    # ==================================================

    def test_lifecycle_other_age_band_remains_published(
        self,
    ):

        version_id = self.create_approved_version()

        version = self.get_version(version_id)

        now = datetime.now(timezone.utc)

        # Controlled SQL fixture representing an
        # already-published different age band.

        other_version = StoryVersion(
            id=uuid.uuid4(),
            storybook_id=version.storybook_id,
            age_band="7-8",
            language_code=version.language_code,
            version_number=1,
            title=version.title,
            description=version.description,
            status="published",
            generated_at=now,
            submitted_at=now,
            reviewed_by=self.administrator_id,
            reviewed_at=now,
            review_notes=self.review_notes,
            published_by=self.administrator_id,
            published_at=now,
        )

        self.db.add(other_version)

        self.db.commit()

        other_version_id = other_version.id

        self.publish_version(version_id)

        self.assertEqual(
            self.get_version(other_version_id).status,
            "published",
        )

        self.assertEqual(
            self.get_version(version_id).status,
            "published",
        )

        # Withdrawing the 4-6 version must not
        # change the other age band's status.

        self.withdraw_version(version_id)

        other_version = self.get_version(
            other_version_id
        )

        storybook = self.get_storybook(
            other_version.storybook_id
        )

        self.assertEqual(
            other_version.status,
            "published",
        )

        self.assertEqual(
            storybook.status,
            "published",
        )

    # ==================================================
    # CONCURRENT PUBLICATION
    # ==================================================

    def test_lifecycle_concurrent_publication(
        self,
    ):

        first_id = self.create_approved_version()

        second_id = self.create_approved_version()

        first = self.get_version(first_id)

        storybook_id = first.storybook_id

        age_band = first.age_band

        language_code = first.language_code

        administrator_id = self.administrator_id

        # Release any transaction held by the
        # main test session before starting workers.

        self.db.rollback()

        barrier = Barrier(2)

        def publish_in_worker(version_id):

            with TestSessionLocal() as worker_db:

                worker_db.execute(
                    text(
                        "SET LOCAL lock_timeout = '10s'"
                    )
                )

                barrier.wait(timeout=10)

                return publish_storybook_version(
                    db=worker_db,
                    story_version_id=version_id,
                    administrator_id=administrator_id,
                )

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            first_future = executor.submit(
                publish_in_worker,
                first_id,
            )

            second_future = executor.submit(
                publish_in_worker,
                second_id,
            )

            first_result = first_future.result(
                timeout=30
            )

            second_result = second_future.result(
                timeout=30
            )

        self.assertEqual(
            first_result["status"],
            "published",
        )

        self.assertEqual(
            second_result["status"],
            "published",
        )

        self.db.expire_all()

        first = self.get_version(first_id)

        second = self.get_version(second_id)

        self.assertEqual(
            {first.status, second.status},
            {"published", "withdrawn"},
        )

        published = self.get_published_versions(
            storybook_id,
            age_band,
            language_code,
        )

        self.assertEqual(
            len(published),
            1,
        )

        self.assertIn(
            published[0].id,
            {first_id, second_id},
        )

    # ==================================================
    # COMPLETE LIFECYCLE
    # ==================================================

    def test_lifecycle_complete_persisted_workflow(
        self,
    ):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.approve_version(version_id)

        self.publish_version(version_id)

        self.withdraw_version(version_id)

        with TestSessionLocal() as verification_db:

            version = verification_db.get(
                StoryVersion,
                version_id,
            )

            self.assertEqual(
                version.status,
                "withdrawn",
            )

            self.assertIsNotNone(
                version.submitted_at
            )

            self.assertIsNotNone(
                version.reviewed_at
            )

            self.assertIsNotNone(
                version.published_at
            )

            self.assertIsNotNone(
                version.withdrawn_at
            )

            self.assertLessEqual(
                version.submitted_at,
                version.reviewed_at,
            )

            self.assertLessEqual(
                version.reviewed_at,
                version.published_at,
            )

            self.assertLessEqual(
                version.published_at,
                version.withdrawn_at,
            )

            self.assertEqual(
                version.reviewed_by,
                self.administrator_id,
            )

            self.assertEqual(
                version.published_by,
                self.administrator_id,
            )

            self.assertEqual(
                version.withdrawn_by,
                self.administrator_id,
            )


if __name__ == "__main__":

    print(
        "\nStorybook lifecycle integration database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)