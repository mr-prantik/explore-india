import unittest

from unittest.mock import patch

from sqlalchemy import select, update

import test_storybook_lifecycle_postgres as lifecycle_tests

from app.models import (
    StoryVersion,
    StoryPage,
    StoryActivity,
    StoryFact,
    StorySource,
)

from app.services.storybook_integrity import (
    StorybookIntegrityError,
    build_storybook_content_payload,
    generate_storybook_content_fingerprint,
    validate_approved_content_fingerprint,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


class TestStorybookIntegrityPostgres(
    lifecycle_tests.TestStorybookLifecyclePostgres
):

    # ==================================================
    # HELPERS
    # ==================================================

    def fingerprint(
        self,
        version_id,
    ):

        return generate_storybook_content_fingerprint(
            db=self.db,
            story_version_id=version_id,
        )

    def verify_fingerprint(
        self,
        version_id,
    ):

        return validate_approved_content_fingerprint(
            db=self.db,
            story_version_id=version_id,
        )

    def modify_record(
        self,
        model,
        record_id,
        **changes,
    ):

        self.db.execute(
            update(model)
            .where(
                model.id == record_id
            )
            .values(**changes)
        )

        self.db.commit()

        self.db.expire_all()

    def first_page(
        self,
        version_id,
    ):

        return self.db.execute(
            select(StoryPage)
            .where(
                StoryPage.story_version_id
                == version_id
            )
            .order_by(
                StoryPage.page_number
            )
            .limit(1)
        ).scalar_one()

    def first_activity(
        self,
        version_id,
    ):

        return self.db.execute(
            select(StoryActivity)
            .where(
                StoryActivity.story_version_id
                == version_id
            )
            .order_by(
                StoryActivity.sequence
            )
            .limit(1)
        ).scalar_one()

    def assert_content_changed(
        self,
        version_id,
        original,
    ):

        modified = self.fingerprint(version_id)

        self.assertNotEqual(
            original,
            modified,
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.verify_fingerprint(
                version_id
            )

        self.db.rollback()

    # ==================================================
    # FINGERPRINT GENERATION
    # ==================================================

    def test_integrity_persisted_draft_fingerprint(self):

        version_id = self.create_draft()

        fingerprint = self.fingerprint(
            version_id
        )

        self.assertEqual(
            len(fingerprint),
            64,
        )

        self.assertIsNone(
            self.get_version(
                version_id
            ).approved_content_fingerprint
        )

    def test_integrity_deterministic_database_fingerprint(
        self,
    ):

        version_id = self.create_draft()

        first = self.fingerprint(
            version_id
        )

        with TestSessionLocal() as verification_db:

            second = (
                generate_storybook_content_fingerprint(
                    db=verification_db,
                    story_version_id=version_id,
                )
            )

        self.assertEqual(
            first,
            second,
        )

    def test_integrity_payload_contains_dependencies(
        self,
    ):

        version_id = self.create_draft()

        payload = build_storybook_content_payload(
            db=self.db,
            story_version_id=version_id,
        )

        self.assertGreater(
            len(payload["pages"]),
            0,
        )

        self.assertGreater(
            len(payload["activities"]),
            0,
        )

        self.assertGreater(
            len(payload["fact_references"]),
            0,
        )

        self.assertGreater(
            len(payload["source_references"]),
            0,
        )

    def test_integrity_fingerprinting_is_read_only(
        self,
    ):

        version_id = self.create_draft()

        with patch.object(
            self.db,
            "commit",
        ) as mock_commit:

            fingerprint = self.fingerprint(
                version_id
            )

            self.assertEqual(
                len(fingerprint),
                64,
            )

            mock_commit.assert_not_called()

    # ==================================================
    # APPROVAL INTEGRITY
    # ==================================================

    def test_integrity_approval_fingerprint_persisted(
        self,
    ):

        version_id = self.create_approved_version()

        version = self.get_version(
            version_id
        )

        self.assertIsNotNone(
            version.approved_content_fingerprint
        )

        self.assertEqual(
            len(
                version.approved_content_fingerprint
            ),
            64,
        )

        self.assertEqual(
            version.approved_content_fingerprint,
            self.fingerprint(version_id),
        )

    def test_integrity_approved_content_verifies(
        self,
    ):

        version_id = self.create_approved_version()

        current = self.verify_fingerprint(
            version_id
        )

        self.assertEqual(
            current,
            self.get_version(
                version_id
            ).approved_content_fingerprint,
        )

    def test_integrity_rejected_version_has_no_fingerprint(
        self,
    ):

        version_id = self.create_draft()

        self.submit_version(version_id)

        self.reject_version(version_id)

        self.assertIsNone(
            self.get_version(
                version_id
            ).approved_content_fingerprint
        )

    # ==================================================
    # CONTENT MODIFICATION DETECTION
    # ==================================================

    def test_integrity_changed_title(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        self.modify_record(
            StoryVersion,
            version_id,
            title="Modified Adventure Title",
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_description(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        self.modify_record(
            StoryVersion,
            version_id,
            description="Modified storybook description.",
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_page_text(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            page_text=page.page_text + "!",
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_illustration_url(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            illustration_url=(
                "https://example.com/"
                "modified-illustration.png"
            ),
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_illustration_prompt(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            illustration_prompt=(
                "A completely different illustration."
            ),
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_alt_text(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            alt_text="Modified alternative text.",
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_narration_url(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            narration_url=(
                "https://example.com/"
                "test-narration.mp3"
            ),
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_activity_answer(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        activity = self.first_activity(
            version_id
        )

        content = dict(activity.content)

        original_index = (
            content["correct_option_index"]
        )

        total_options = len(
            content["options"]
        )

        content["correct_option_index"] = (
            (original_index + 1)
            % total_options
        )

        self.assertNotEqual(
            original_index,
            content["correct_option_index"],
        )

        self.modify_record(
            StoryActivity,
            activity.id,
            content=content,
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_activity_question(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        activity = self.first_activity(
            version_id
        )

        content = dict(activity.content)

        content["question"] = (
            content["question"] + "!"
        )

        self.modify_record(
            StoryActivity,
            activity.id,
            content=content,
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_fact_reference(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        page = self.first_page(
            version_id
        )

        reference = self.db.execute(
            select(StoryFact)
            .where(
                StoryFact.story_page_id
                == page.id
            )
            .limit(1)
        ).scalar_one()

        self.modify_record(
            StoryFact,
            reference.id,
            fact_fingerprint="0" * 64,
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    def test_integrity_changed_source_snapshot(self):

        version_id = self.create_approved_version()

        original = self.fingerprint(
            version_id
        )

        reference = self.db.execute(
            select(StorySource)
            .where(
                StorySource.story_version_id
                == version_id
            )
            .limit(1)
        ).scalar_one()

        self.modify_record(
            StorySource,
            reference.id,
            publisher_snapshot=(
                "Modified source publisher"
            ),
        )

        self.assert_content_changed(
            version_id,
            original,
        )

    # ==================================================
    # PUBLICATION SECURITY
    # ==================================================

    def test_integrity_modified_content_blocks_publication(
        self,
    ):

        version_id = self.create_approved_version()

        page = self.first_page(version_id)

        self.modify_record(
            StoryPage,
            page.id,
            page_text=page.page_text + "!",
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.publish_version(version_id)

        version = self.get_version(version_id)

        self.assertEqual(
            version.status,
            "approved",
        )

        self.assertIsNone(
            version.published_at
        )

    def test_integrity_missing_fingerprint_blocks_publication(
        self,
    ):

        version_id = self.create_approved_version()

        self.modify_record(
            StoryVersion,
            version_id,
            approved_content_fingerprint=None,
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.publish_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "approved",
        )

    def test_integrity_invalid_fingerprint_blocks_publication(
        self,
    ):

        version_id = self.create_approved_version()

        self.modify_record(
            StoryVersion,
            version_id,
            approved_content_fingerprint=(
                "not-a-valid-fingerprint"
            ),
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.publish_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "approved",
        )

    def test_integrity_wrong_fingerprint_blocks_publication(
        self,
    ):

        version_id = self.create_approved_version()

        self.modify_record(
            StoryVersion,
            version_id,
            approved_content_fingerprint="0" * 64,
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.publish_version(version_id)

        self.assertEqual(
            self.get_version(version_id).status,
            "approved",
        )

    def test_integrity_invalid_replacement_preserves_publication(
        self,
    ):

        first_id = self.create_published_version()

        second_id = self.create_approved_version()

        page = self.first_page(
            second_id
        )

        self.modify_record(
            StoryPage,
            page.id,
            illustration_url=(
                "https://example.com/"
                "modified-after-approval.png"
            ),
        )

        with self.assertRaises(
            StorybookIntegrityError
        ):

            self.publish_version(second_id)

        first = self.get_version(first_id)

        second = self.get_version(second_id)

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
    # LIFECYCLE STABILITY
    # ==================================================

    def test_integrity_publication_preserves_fingerprint(
        self,
    ):

        version_id = self.create_approved_version()

        approved_fingerprint = (
            self.get_version(
                version_id
            ).approved_content_fingerprint
        )

        self.publish_version(version_id)

        self.assertEqual(
            self.fingerprint(version_id),
            approved_fingerprint,
        )

        self.assertEqual(
            self.get_version(
                version_id
            ).approved_content_fingerprint,
            approved_fingerprint,
        )

    def test_integrity_withdrawal_preserves_fingerprint(
        self,
    ):

        version_id = self.create_published_version()

        approved_fingerprint = (
            self.get_version(
                version_id
            ).approved_content_fingerprint
        )

        self.withdraw_version(version_id)

        self.assertEqual(
            self.fingerprint(version_id),
            approved_fingerprint,
        )

        self.assertEqual(
            self.get_version(
                version_id
            ).approved_content_fingerprint,
            approved_fingerprint,
        )


if __name__ == "__main__":

    print(
        "\nStorybook integrity integration database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)