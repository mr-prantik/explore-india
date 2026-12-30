import hashlib
import unittest
import uuid

from datetime import datetime, timezone

from sqlalchemy import (
    delete,
    insert,
    select,
    text,
)

from sqlalchemy.exc import IntegrityError

from app.database import engine

from app.test_database import (
    test_engine,
    verify_test_database,
)

from app.models import (
    Parent,
    Destination,
    LearningCategory,
    Storybook,
    StoryVersion,
    StoryPage,
    IllustrationAsset,
)

from app.services.media.keys import (
    MediaKind,
    build_media_key,
)


EXPECTED_TEST_DATABASE = "explore_india_test"


class TestIllustrationAssetPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database = verify_test_database()

        if database != EXPECTED_TEST_DATABASE:

            raise RuntimeError(
                "Unsafe integration test database."
            )

        if test_engine.url.database != EXPECTED_TEST_DATABASE:

            raise RuntimeError(
                "Unexpected test engine database."
            )

        if engine.url.database == test_engine.url.database:

            raise RuntimeError(
                "Application and test databases must differ."
            )

        print(
            "\nIllustration integration database:",
            database,
        )

    def setUp(self):

        self.connection = test_engine.connect()

        self.addCleanup(
            self.connection.close
        )

        self.transaction = (
            self.connection.begin()
        )

        self.addCleanup(
            self.rollback_transaction
        )

        actual_database = self.connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != EXPECTED_TEST_DATABASE:

            raise RuntimeError(
                "Integration database verification failed."
            )

        self.now = datetime.now(timezone.utc)

        self.unique_suffix = uuid.uuid4().hex

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.storybook_id = uuid.uuid4()
        self.version_id = uuid.uuid4()
        self.page_id = uuid.uuid4()
        self.reviewer_id = uuid.uuid4()

        self.digest = hashlib.sha256(
            b"simulated illustration content"
        ).hexdigest()

        self.context_fingerprint = hashlib.sha256(
            b"simulated story page context"
        ).hexdigest()

        self.storage_key = build_media_key(
            media_kind=MediaKind.ILLUSTRATION,
            sha256_digest=self.digest,
            content_type="image/png",
        )

        self.create_fixtures()

    def rollback_transaction(self):

        if self.transaction.is_active:

            self.transaction.rollback()

    def create_fixtures(self):

        self.connection.execute(
            insert(Parent.__table__).values(
                id=self.reviewer_id,
                email=(
                    f"illustration-{self.unique_suffix}"
                    "@example.test"
                ),
                password_hash="test-only-placeholder",
                is_verified=True,
            )
        )

        self.connection.execute(
            insert(Destination.__table__).values(
                id=self.destination_id,
                name=(
                    f"Illustration Test "
                    f"{self.unique_suffix}"
                ),
                slug=(
                    f"illustration-{self.unique_suffix}"
                ),
                destination_type="state",
                is_active=True,
            )
        )

        self.connection.execute(
            insert(LearningCategory.__table__).values(
                id=self.category_id,
                name=(
                    f"Test Category "
                    f"{self.unique_suffix}"
                ),
                slug=(
                    f"category-{self.unique_suffix}"
                ),
                description=(
                    "Temporary learning category "
                    "for illustration integration testing."
                ),
                icon="book",
            )
        )

        self.connection.execute(
            insert(Storybook.__table__).values(
                id=self.storybook_id,
                destination_id=self.destination_id,
                category_id=self.category_id,
                title="Illustration Test Storybook",
                description="Temporary integration story.",
                status="draft",
            )
        )

        self.connection.execute(
            insert(StoryVersion.__table__).values(
                id=self.version_id,
                storybook_id=self.storybook_id,
                age_band="4-6",
                language_code="en",
                version_number=1,
                status="draft",
                title="Illustration Test Version",
                description="Temporary story version.",
            )
        )

        self.connection.execute(
            insert(StoryPage.__table__).values(
                id=self.page_id,
                story_version_id=self.version_id,
                page_number=1,
                page_text=(
                    "Our magical train visits India."
                ),
                illustration_prompt=(
                    "A friendly magical train."
                ),
                alt_text=(
                    "A colourful train."
                ),
            )
        )

    def asset_values(self, **overrides):

        values = {

            "id": uuid.uuid4(),

            "story_page_id": self.page_id,

            "storage_backend": "local",

            "storage_key": self.storage_key,

            "sha256_digest": self.digest,

            "content_type": "image/png",

            "size_bytes": 100_000,

            "width": 1024,

            "height": 768,

            "provider_name": "test-provider",

            "model_name": "test-model",

            "prompt_snapshot": (
                "A friendly magical train."
            ),

            "page_context_fingerprint": (
                self.context_fingerprint
            ),

            "config_version": 1,

            "alt_text": "A colourful train.",

            "generated_at": self.now,

            "created_at": self.now,
        }

        values.update(overrides)

        return values

    def insert_asset(self, **overrides):

        values = self.asset_values(
            **overrides
        )

        self.connection.execute(
            insert(IllustrationAsset.__table__).values(
                **values
            )
        )

        return values["id"]

    def read_asset(self, asset_id):

        return self.connection.execute(
            select(IllustrationAsset.__table__)
            .where(
                IllustrationAsset.id == asset_id
            )
        ).mappings().one_or_none()

    def approved_values(self):

        return {
            "review_status": "approved",
            "reviewed_by": self.reviewer_id,
            "reviewed_at": self.now,
            "review_notes": (
                "Illustration reviewed successfully."
            ),
        }

    def rejected_values(self):

        return {
            "review_status": "rejected",
            "reviewed_by": self.reviewer_id,
            "reviewed_at": self.now,
            "review_notes": (
                "Illustration requires regeneration."
            ),
        }

    def assert_database_rejection(
        self,
        constraint_name=None,
        sqlstate=None,
        **overrides,
    ):

        with self.assertRaises(
            IntegrityError
        ) as error:

            with self.connection.begin_nested():

                self.insert_asset(
                    **overrides
                )

        original_error = error.exception.orig

        if constraint_name is not None:

            actual_constraint = (
                original_error.diag.constraint_name
            )

            self.assertEqual(
                actual_constraint,
                constraint_name,
            )

        if sqlstate is not None:

            self.assertEqual(
                original_error.sqlstate,
                sqlstate,
            )

    # -------------------------------------------------
    # Persistence and default values
    # -------------------------------------------------

    def test_valid_asset_insertion(self):

        asset_id = self.insert_asset()

        asset = self.read_asset(
            asset_id
        )

        self.assertIsNotNone(asset)

        self.assertEqual(
            asset["story_page_id"],
            self.page_id,
        )

        self.assertEqual(
            asset["sha256_digest"],
            self.digest,
        )

        self.assertEqual(
            asset["storage_key"],
            self.storage_key,
        )

    def test_default_review_and_attachment_status(self):

        asset_id = self.insert_asset()

        asset = self.read_asset(
            asset_id
        )

        self.assertEqual(
            asset["review_status"],
            "pending",
        )

        self.assertFalse(
            asset["is_attached"]
        )

        self.assertIsNone(
            asset["reviewed_by"]
        )

        self.assertIsNone(
            asset["reviewed_at"]
        )

    def test_multiple_candidates_same_page(self):

        first_id = self.insert_asset()

        second_id = self.insert_asset()

        self.assertNotEqual(
            first_id,
            second_id,
        )

        rows = self.connection.execute(
            select(IllustrationAsset.__table__)
            .where(
                IllustrationAsset.story_page_id
                == self.page_id
            )
        ).all()

        self.assertEqual(
            len(rows),
            2,
        )

    # -------------------------------------------------
    # File metadata validation
    # -------------------------------------------------

    def test_unsupported_content_type(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_content_type"
            ),
            content_type="image/svg+xml",
        )

    def test_oversized_image_metadata(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_size"
            ),
            size_bytes=5_242_881,
        )

    def test_zero_byte_image_metadata(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_size"
            ),
            size_bytes=0,
        )

    def test_invalid_image_dimensions(self):

        invalid_dimensions = [
            (0, 768),
            (1024, 0),
            (-1, 768),
            (2049, 768),
            (1024, 2049),
        ]

        for width, height in invalid_dimensions:

            with self.subTest(
                width=width,
                height=height,
            ):

                self.assert_database_rejection(
                    constraint_name=(
                        "check_illustration_dimensions"
                    ),
                    width=width,
                    height=height,
                )

    def test_invalid_sha256_length(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_sha256"
            ),
            sha256_digest="abc",
        )

    def test_invalid_context_fingerprint_length(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_context_fingerprint"
            ),
            page_context_fingerprint="invalid",
        )

    def test_invalid_configuration_version(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_config_version"
            ),
            config_version=0,
        )

    # -------------------------------------------------
    # Review and attachment controls
    # -------------------------------------------------

    def test_invalid_review_status(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_review_status"
            ),
            review_status="published",
            reviewed_at=self.now,
            review_notes="Test review notes.",
        )

    def test_approval_without_review_audit(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_review_audit"
            ),
            review_status="approved",
        )

    def test_blank_review_notes_blocked(self):

        values = self.approved_values()

        values["review_notes"] = "   "

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_review_audit"
            ),
            **values,
        )

    def test_pending_illustration_attachment_blocked(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_attachment"
            ),
            review_status="pending",
            is_attached=True,
        )

    def test_rejected_illustration_attachment_blocked(self):

        self.assert_database_rejection(
            constraint_name=(
                "check_illustration_attachment"
            ),
            is_attached=True,
            **self.rejected_values(),
        )

    def test_approved_illustration_attachment(self):

        asset_id = self.insert_asset(
            is_attached=True,
            **self.approved_values(),
        )

        asset = self.read_asset(
            asset_id
        )

        self.assertTrue(
            asset["is_attached"]
        )

        self.assertEqual(
            asset["review_status"],
            "approved",
        )

        self.assertEqual(
            asset["reviewed_by"],
            self.reviewer_id,
        )

    def test_multiple_attached_illustrations_blocked(self):

        self.insert_asset(
            is_attached=True,
            **self.approved_values(),
        )

        self.assert_database_rejection(
            constraint_name=(
                "uq_attached_illustration_per_page"
            ),
            sqlstate="23505",
            is_attached=True,
            **self.approved_values(),
        )

    # -------------------------------------------------
    # Foreign keys
    # -------------------------------------------------

    def test_invalid_story_page_reference(self):

        self.assert_database_rejection(
            sqlstate="23503",
            story_page_id=uuid.uuid4(),
        )

    def test_invalid_reviewer_reference(self):

        values = self.approved_values()

        values["reviewed_by"] = uuid.uuid4()

        self.assert_database_rejection(
            sqlstate="23503",
            **values,
        )

    def test_page_deletion_cascades(self):

        asset_id = self.insert_asset()

        self.connection.execute(
            delete(StoryPage.__table__)
            .where(
                StoryPage.id == self.page_id
            )
        )

        self.assertIsNone(
            self.read_asset(asset_id)
        )

    def test_reviewer_deletion_preserves_illustration(self):

        asset_id = self.insert_asset(
            **self.approved_values(),
        )

        self.connection.execute(
            delete(Parent.__table__)
            .where(
                Parent.id == self.reviewer_id
            )
        )

        asset = self.read_asset(
            asset_id
        )

        self.assertIsNotNone(asset)

        self.assertIsNone(
            asset["reviewed_by"]
        )

        self.assertEqual(
            asset["review_status"],
            "approved",
        )

        self.assertIsNotNone(
            asset["reviewed_at"]
        )

        self.assertIsNotNone(
            asset["review_notes"]
        )

    # -------------------------------------------------
    # Transaction integrity
    # -------------------------------------------------

    def test_transaction_rollback(self):

        savepoint = (
            self.connection.begin_nested()
        )

        asset_id = self.insert_asset()

        self.assertIsNotNone(
            self.read_asset(asset_id)
        )

        savepoint.rollback()

        self.assertIsNone(
            self.read_asset(asset_id)
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)