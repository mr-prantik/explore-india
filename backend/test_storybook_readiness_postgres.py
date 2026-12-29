import unittest
import uuid

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import delete, select, update

import test_storybook_persistence_postgres as persistence_tests

from app.models import (
    KnowledgeFact,
    KnowledgeSource,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
    validate_storybook_readiness,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.test_database import verify_test_database


class TestStorybookReadinessPostgres(
    persistence_tests.TestStorybookPersistencePostgres
):

    def prepare_storybook(self):

        result = self.persist()

        version_id = uuid.UUID(
            result["story_version_id"]
        )

        return result, version_id

    def get_pages(self, version_id):

        return self.db.execute(
            select(StoryPage)
            .where(
                StoryPage.story_version_id == version_id
            )
            .order_by(StoryPage.page_number)
        ).scalars().all()

    def get_activities(self, version_id):

        return self.db.execute(
            select(StoryActivity)
            .where(
                StoryActivity.story_version_id == version_id
            )
            .order_by(StoryActivity.sequence)
        ).scalars().all()

    def get_page_reference(self, version_id):

        pages = self.get_pages(version_id)

        return self.db.execute(
            select(StoryFact)
            .where(
                StoryFact.story_page_id == pages[0].id
            )
        ).scalars().first()

    def update_record_for_readiness(
        self,
        model,
        record_id,
        **changes,
    ):

        self.db.execute(
            update(model)
            .where(model.id == record_id)
            .values(**changes)
        )

        self.db.commit()

        self.db.expire_all()

    def check_readiness(
        self,
        version_id,
        require_illustrations=False,
    ):

        return validate_storybook_readiness(
            db=self.db,
            story_version_id=version_id,
            require_illustrations=require_illustrations,
        )

    def assert_not_ready(
        self,
        version_id,
        require_illustrations=False,
    ):

        with self.assertRaises((
            StorybookReadinessError,
            StorybookValidationError,
        )):

            self.check_readiness(
                version_id,
                require_illustrations=require_illustrations,
            )

        self.db.rollback()

    # --------------------------------------------------
    # Successful readiness validation
    # --------------------------------------------------

    def test_readiness_valid_storybook(self):

        result, version_id = self.prepare_storybook()

        readiness = self.check_readiness(version_id)

        self.assertEqual(
            readiness.story_version_id,
            version_id,
        )

        self.assertEqual(
            str(readiness.storybook_id),
            result["storybook_id"],
        )

        self.assertTrue(
            readiness.validation_report.is_valid
        )

        self.assertGreater(
            len(readiness.fact_ids),
            0,
        )

        self.assertGreater(
            len(readiness.source_ids),
            0,
        )

        self.assertEqual(
            readiness.validation_report.page_count,
            result["page_count"],
        )

        self.assertEqual(
            readiness.validation_report.activity_count,
            result["activity_count"],
        )

    def test_readiness_does_not_commit(self):

        _, version_id = self.prepare_storybook()

        with patch.object(
            self.db,
            "commit",
        ) as mock_commit:

            readiness = self.check_readiness(version_id)

            self.assertTrue(
                readiness.validation_report.is_valid
            )

            mock_commit.assert_not_called()

    def test_readiness_does_not_publish(self):

        _, version_id = self.prepare_storybook()

        self.check_readiness(version_id)

        version = self.db.get(
            StoryVersion,
            version_id,
        )

        self.assertEqual(version.status, "draft")

        self.assertIsNone(version.published_at)

        self.assertIsNone(version.published_by)

    # --------------------------------------------------
    # Storybook structure
    # --------------------------------------------------

    def test_readiness_missing_version(self):

        self.assert_not_ready(uuid.uuid4())

    def test_readiness_missing_title(self):

        _, version_id = self.prepare_storybook()

        self.update_record_for_readiness(
            StoryVersion,
            version_id,
            title="",
        )

        self.assert_not_ready(version_id)

    def test_readiness_missing_generation_timestamp(self):

        _, version_id = self.prepare_storybook()

        self.update_record_for_readiness(
            StoryVersion,
            version_id,
            generated_at=None,
        )

        self.assert_not_ready(version_id)

    def test_readiness_excessive_page_length(self):

        _, version_id = self.prepare_storybook()

        page = self.get_pages(version_id)[0]

        self.update_record_for_readiness(
            StoryPage,
            page.id,
            page_text="explorer " * 150,
        )

        self.assert_not_ready(version_id)

    def test_readiness_invalid_activity_content(self):

        _, version_id = self.prepare_storybook()

        activity = self.get_activities(version_id)[0]

        self.update_record_for_readiness(
            StoryActivity,
            activity.id,
            content={
                "question": "Incomplete activity."
            },
        )

        self.assert_not_ready(version_id)

    # --------------------------------------------------
    # Knowledge fact eligibility
    # --------------------------------------------------

    def test_readiness_rejected_fact(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        self.update_record_for_readiness(
            KnowledgeFact,
            reference.knowledge_fact_id,
            review_status="rejected",
        )

        self.assert_not_ready(version_id)

    def test_readiness_changed_fact_text(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeFact,
            fact.id,
            fact_text=(
                fact.fact_text + " Modified after generation."
            ),
        )

        self.assert_not_ready(version_id)

    def test_readiness_changed_evidence(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeFact,
            fact.id,
            evidence_excerpt=(
                fact.evidence_excerpt
                + " Evidence modified after generation."
            ),
        )

        self.assert_not_ready(version_id)

    def test_readiness_invalid_fact_fingerprint(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        self.update_record_for_readiness(
            StoryFact,
            reference.id,
            fact_fingerprint="0" * 64,
        )

        self.assert_not_ready(version_id)

    # --------------------------------------------------
    # Current source permissions
    # --------------------------------------------------

    def test_readiness_revoked_source(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeSource,
            fact.knowledge_source_id,
            verification_status="rejected",
        )

        self.assert_not_ready(version_id)

    def test_readiness_expired_source_permissions(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeSource,
            fact.knowledge_source_id,
            permission_expires_at=(
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ),
        )

        self.assert_not_ready(version_id)

    def test_readiness_commercial_permission_revoked(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeSource,
            fact.knowledge_source_id,
            commercial_use_allowed=False,
        )

        self.assert_not_ready(version_id)

    def test_readiness_adaptation_permission_revoked(self):

        _, version_id = self.prepare_storybook()

        reference = self.get_page_reference(version_id)

        fact = self.db.get(
            KnowledgeFact,
            reference.knowledge_fact_id,
        )

        self.update_record_for_readiness(
            KnowledgeSource,
            fact.knowledge_source_id,
            educational_adaptation_allowed=False,
        )

        self.assert_not_ready(version_id)

    # --------------------------------------------------
    # Source traceability and attribution snapshots
    # --------------------------------------------------

    def test_readiness_missing_version_source(self):

        _, version_id = self.prepare_storybook()

        self.db.execute(
            delete(StorySource).where(
                StorySource.story_version_id == version_id
            )
        )

        self.db.commit()

        self.assert_not_ready(version_id)

    def test_readiness_missing_page_source(self):

        _, version_id = self.prepare_storybook()

        page = self.get_pages(version_id)[0]

        self.db.execute(
            delete(StorySource).where(
                StorySource.story_page_id == page.id
            )
        )

        self.db.commit()

        self.assert_not_ready(version_id)

    def test_readiness_modified_source_snapshot(self):

        _, version_id = self.prepare_storybook()

        reference = self.db.execute(
            select(StorySource)
            .where(
                StorySource.story_version_id == version_id
            )
        ).scalars().first()

        self.update_record_for_readiness(
            StorySource,
            reference.id,
            publisher_snapshot="Incorrect Publisher",
        )

        self.assert_not_ready(version_id)

    def test_readiness_missing_page_fact_reference(self):

        _, version_id = self.prepare_storybook()

        page = self.get_pages(version_id)[0]

        self.db.execute(
            delete(StoryFact).where(
                StoryFact.story_page_id == page.id
            )
        )

        self.db.commit()

        self.assert_not_ready(version_id)

    # --------------------------------------------------
    # Illustration readiness
    # --------------------------------------------------

    def test_readiness_illustrations_optional(self):

        _, version_id = self.prepare_storybook()

        readiness = self.check_readiness(
            version_id,
            require_illustrations=False,
        )

        self.assertTrue(
            readiness.validation_report.is_valid
        )

    def test_readiness_missing_required_illustrations(self):

        _, version_id = self.prepare_storybook()

        self.assert_not_ready(
            version_id,
            require_illustrations=True,
        )

    def test_readiness_illustration_urls_present(self):

        _, version_id = self.prepare_storybook()

        pages = self.get_pages(version_id)

        for page in pages:

            page.illustration_url = (
                "https://example.com/test-assets/"
                f"page-{page.page_number}.png"
            )

        self.db.commit()

        readiness = self.check_readiness(
            version_id,
            require_illustrations=True,
        )

        self.assertTrue(
            readiness.validation_report.is_valid
        )

    def test_readiness_blank_illustration_url(self):

        _, version_id = self.prepare_storybook()

        pages = self.get_pages(version_id)

        for page in pages:

            page.illustration_url = (
                "https://example.com/test-assets/page.png"
            )

        pages[0].illustration_url = "   "

        self.db.commit()

        self.assert_not_ready(
            version_id,
            require_illustrations=True,
        )


if __name__ == "__main__":

    print(
        "\nStorybook readiness integration database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)