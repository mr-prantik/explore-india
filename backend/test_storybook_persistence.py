import unittest
import uuid

from datetime import datetime, timezone

from types import SimpleNamespace

from unittest.mock import MagicMock

from app.services.storybook_persistence import (
    StorybookPersistenceError,
    create_source_reference,
    persist_storybook,
)


class TestStorybookPersistence(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.now = datetime.now(timezone.utc)

        self.source = SimpleNamespace(

            id=uuid.uuid4(),

            publisher="Simulated Publisher",

            source_title="Simulated Source",

            source_url="https://example.com/test-source",

            license_name="Simulated Licence",

            attribution_required=True,

            attribution_text="Credit: Simulated Publisher",

            permission_reviewed_at=self.now,

            permission_expires_at=None,
        )

    def test_version_source_reference(self):

        version_id = uuid.uuid4()

        reference = create_source_reference(

            db=self.db,

            source=self.source,

            story_version_id=version_id,
        )

        self.assertEqual(
            reference.story_version_id,
            version_id,
        )

        self.assertIsNone(
            reference.story_page_id
        )

        self.assertEqual(
            reference.knowledge_source_id,
            self.source.id,
        )

        self.assertEqual(
            reference.publisher_snapshot,
            self.source.publisher,
        )

        self.assertEqual(
            reference.license_name_snapshot,
            self.source.license_name,
        )

        self.assertEqual(
            reference.attribution_text_snapshot,
            self.source.attribution_text,
        )

        self.assertTrue(
            reference.attribution_required_snapshot
        )

        self.db.add.assert_called_once_with(
            reference
        )

    def test_page_source_reference(self):

        page_id = uuid.uuid4()

        reference = create_source_reference(

            db=self.db,

            source=self.source,

            story_page_id=page_id,
        )

        self.assertEqual(
            reference.story_page_id,
            page_id,
        )

        self.assertIsNone(
            reference.story_version_id
        )

        self.assertEqual(
            reference.permission_reviewed_at_snapshot,
            self.now,
        )

    def test_missing_source_target_blocked(self):

        with self.assertRaises(
            StorybookPersistenceError
        ):

            create_source_reference(

                db=self.db,

                source=self.source,
            )

        self.db.add.assert_not_called()

    def test_multiple_source_targets_blocked(self):

        with self.assertRaises(
            StorybookPersistenceError
        ):

            create_source_reference(

                db=self.db,

                source=self.source,

                story_version_id=uuid.uuid4(),

                story_page_id=uuid.uuid4(),
            )

        self.db.add.assert_not_called()

    def test_invalid_generation_result_blocked(self):

        with self.assertRaises(
            StorybookPersistenceError
        ):

            persist_storybook(

                db=self.db,

                generation=None,
            )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()


if __name__ == "__main__":

    unittest.main(verbosity=2)