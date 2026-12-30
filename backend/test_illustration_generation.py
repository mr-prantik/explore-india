import tempfile
import unittest
import uuid

from dataclasses import replace

from datetime import datetime, timezone

from io import BytesIO

from pathlib import Path

from types import SimpleNamespace

from unittest.mock import MagicMock, patch

from PIL import Image

from app.models import IllustrationAsset

from app.services.ai.illustration_base import (
    IllustrationProvider,
    IllustrationProviderResult,
    IllustrationProviderError,
)

from app.services.illustration_context import (
    IllustrationContextError,
    IllustrationPageNotFoundError,
)

from app.services.illustration_generation import (
    IllustrationGenerationError,
    generate_storybook_illustration,
)

from app.services.illustration_persistence import (
    IllustrationContextChangedError,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationSupportingFact,
)

from app.services.illustration_validation import (
    IllustrationValidationError,
)

from app.services.illustration_integrity import (
    IllustrationIntegrityError,
)

from app.services.media.config import (
    MediaSettings,
)

from app.services.media.storage import (
    LocalMediaStorage,
    MediaStorageError,
)

from app.services.storybook_lifecycle import (
    StorybookAdministratorError,
)


GENERATION_MODULE = (
    "app.services.illustration_generation"
)

PERSISTENCE_MODULE = (
    "app.services.illustration_persistence"
)


class FakeIllustrationProvider(
    IllustrationProvider
):
    """
    Offline image generation provider.

    Returns a real PNG produced locally using Pillow.
    No external API requests are performed.
    """

    def __init__(self):

        self.call_count = 0

        self.last_request = None

        self.before_return = None

        self.closed = False

        with BytesIO() as buffer:

            with Image.new(

                "RGB",

                (800, 600),

                "orange",

            ) as image:

                image.save(

                    buffer,

                    format="PNG",
                )

            image_bytes = buffer.getvalue()

        self.result = IllustrationProviderResult(

            image_bytes=image_bytes,

            content_type="image/png",

            provider_name="test-provider",

            model_name="test-image-model",

            generated_at=datetime.now(
                timezone.utc
            ),
        )

    def generate_illustration(
        self,
        request,
    ):

        self.call_count += 1

        self.last_request = request

        if self.before_return is not None:

            self.before_return()

        return self.result

    def close(self):

        self.closed = True


class TestIllustrationGeneration(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.administrator_id = uuid.uuid4()

        self.page_id = uuid.uuid4()

        self.version_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.fact_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.page = SimpleNamespace(

            id=self.page_id,

            story_version_id=self.version_id,

            alt_text=(
                "A colourful illustration of a train."
            ),
        )

        self.version = SimpleNamespace(

            id=self.version_id,

            storybook_id=self.storybook_id,

            status="draft",
        )

        self.storybook = SimpleNamespace(

            id=self.storybook_id,
        )

        self.context = IllustrationPageContext(

            storybook_id=self.storybook_id,

            story_version_id=self.version_id,

            story_page_id=self.page_id,

            destination_id=self.destination_id,

            category_id=self.category_id,

            destination_name="Rajasthan",

            category_name="Geography",

            age_band="4-6",

            language_code="en",

            page_number=1,

            page_text=(

                "Our magical train visits "

                "Rajasthan."
            ),

            illustration_prompt=(

                "A colourful train travelling "

                "through a simple landscape."
            ),

            supporting_facts=(

                IllustrationSupportingFact(

                    fact_id=self.fact_id,

                    knowledge_source_id=self.source_id,

                    fact_fingerprint="a" * 64,

                    fact_text=(

                        "Rajasthan is a state "

                        "in India."
                    ),
                ),

            ),
        )

        self.db.get.return_value = (
            self.page
        )

        # Temporary private media directory.

        self.temporary_directory = (
            tempfile.TemporaryDirectory()
        )

        self.addCleanup(
            self.temporary_directory.cleanup
        )

        self.root = (

            Path(
                self.temporary_directory.name
            )

            / "media"
        )

        self.root.mkdir()

        self.storage = LocalMediaStorage(

            MediaSettings(

                MEDIA_STORAGE_BACKEND="local",

                MEDIA_ROOT=self.root,

                _env_file=None,
            )
        )

        self.provider = FakeIllustrationProvider()

        self.addCleanup(
            self.provider.close
        )

        # Mock administrator authorization and
        # lifecycle locking during preparation.

        self.prepare_admin = self.start_patch(

            GENERATION_MODULE,

            "require_administrator",

            return_value=SimpleNamespace(
                id=self.administrator_id
            ),
        )

        self.prepare_lock = self.start_patch(

            GENERATION_MODULE,

            "lock_storybook_version",

            return_value=(

                self.storybook,

                self.version,
            ),
        )

        self.prepare_context = self.start_patch(

            GENERATION_MODULE,

            "load_illustration_page_context",

            return_value=self.context,
        )

        # Mock the same database-dependent functions
        # during persistence.

        self.persist_admin = self.start_patch(

            PERSISTENCE_MODULE,

            "require_administrator",

            return_value=SimpleNamespace(
                id=self.administrator_id
            ),
        )

        self.persist_lock = self.start_patch(

            PERSISTENCE_MODULE,

            "lock_storybook_version",

            return_value=(

                self.storybook,

                self.version,
            ),
        )

        self.persist_context = self.start_patch(

            PERSISTENCE_MODULE,

            "load_illustration_page_context",

            return_value=self.context,
        )

    def start_patch(
        self,
        module,
        name,
        **kwargs,
    ):

        patcher = patch(

            f"{module}.{name}",

            **kwargs,
        )

        mock = patcher.start()

        self.addCleanup(
            patcher.stop
        )

        return mock

    def generate(self):

        return generate_storybook_illustration(

            db=self.db,

            provider=self.provider,

            administrator_id=(
                self.administrator_id
            ),

            story_page_id=self.page_id,

            storage=self.storage,
        )

    def stored_files(self):

        return list(
            self.root.rglob("*.png")
        )

    def changed_context(
        self,
        **overrides,
    ):

        values = self.context.model_dump()

        values.update(
            overrides
        )

        return IllustrationPageContext(
            **values
        )

    # -------------------------------------------------
    # Successful generation
    # -------------------------------------------------

    def test_successful_end_to_end_generation(self):

        response = self.generate()

        self.assertEqual(

            response.status,

            "generated_candidate",
        )

        self.assertTrue(
            response.requires_human_review
        )

        self.assertEqual(

            response.asset.story_page_id,

            self.page_id,
        )

        self.assertEqual(

            response.asset.width,

            1024,
        )

        self.assertEqual(

            response.asset.height,

            768,
        )

        self.assertEqual(

            len(self.stored_files()),

            1,
        )

        self.db.commit.assert_called_once()

    def test_generated_asset_is_pending_and_unattached(self):

        response = self.generate()

        self.assertEqual(

            response.asset.review_status,

            "pending",
        )

        self.assertFalse(
            response.asset.is_attached
        )

        self.assertIsNone(
            response.asset.reviewed_by
        )

        self.assertIsNone(
            response.asset.reviewed_at
        )

        self.assertIsNone(
            response.asset.review_notes
        )

    def test_actual_asset_record_added(self):

        self.generate()

        self.db.add.assert_called_once()

        record = self.db.add.call_args.args[0]

        self.assertIsInstance(

            record,

            IllustrationAsset,
        )

        self.assertEqual(

            record.story_page_id,

            self.page_id,
        )

        self.assertEqual(

            record.provider_name,

            "test-provider",
        )

        self.assertTrue(
            record.prompt_snapshot
        )

        self.assertEqual(

            len(record.page_context_fingerprint),

            64,
        )

        self.db.flush.assert_called_once()

    def test_correct_grounded_prompt_sent_to_provider(self):

        self.generate()

        prompt = self.provider.last_request.prompt

        self.assertIn(
            "Rajasthan",
            prompt,
        )

        self.assertIn(
            "Geography",
            prompt,
        )

        self.assertIn(
            self.context.supporting_facts[0].fact_text,
            prompt,
        )

        self.assertNotIn(

            str(self.page_id),

            prompt,
        )

    # -------------------------------------------------
    # Authorization and preparation
    # -------------------------------------------------

    def test_unauthorized_administrator_blocked(self):

        self.prepare_admin.side_effect = (
            StorybookAdministratorError(
                "Administrator access required."
            )
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate()

        self.assertEqual(
            self.provider.call_count,
            0,
        )

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.prepare_lock.assert_not_called()

    def test_missing_story_page_blocked(self):

        self.db.get.return_value = None

        with self.assertRaises(
            IllustrationPageNotFoundError
        ):

            self.generate()

        self.assertEqual(
            self.provider.call_count,
            0,
        )

        self.db.commit.assert_not_called()

    def test_non_draft_generation_blocked(self):

        self.version.status = "published"

        with self.assertRaises(
            IllustrationGenerationError
        ):

            self.generate()

        self.assertEqual(
            self.provider.call_count,
            0,
        )

    def test_invalid_knowledge_context_blocks_generation(self):

        self.prepare_context.side_effect = (
            IllustrationContextError(
                "Supporting knowledge is no longer eligible."
            )
        )

        with self.assertRaises(
            IllustrationContextError
        ):

            self.generate()

        self.assertEqual(
            self.provider.call_count,
            0,
        )

        self.db.add.assert_not_called()

    def test_preparation_transaction_ends_before_ai_request(self):

        def verify_transaction_boundary():

            self.db.rollback.assert_called_once()

            self.db.add.assert_not_called()

            self.db.commit.assert_not_called()

            self.persist_lock.assert_not_called()

        self.provider.before_return = (
            verify_transaction_boundary
        )

        self.generate()

    # -------------------------------------------------
    # Provider and image validation failures
    # -------------------------------------------------

    def test_provider_failure_prevents_persistence(self):

        def fail_provider():

            raise IllustrationProviderError(
                "Simulated provider failure."
            )

        self.provider.before_return = (
            fail_provider
        )

        with self.assertRaises(
            IllustrationProviderError
        ):

            self.generate()

        self.persist_admin.assert_not_called()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.stored_files(),
            [],
        )

    def test_invalid_provider_result_blocked(self):

        self.provider.result = {

            "image_bytes": b"invalid-result"

        }

        with self.assertRaises(
            IllustrationGenerationError
        ):

            self.generate()

        self.persist_admin.assert_not_called()

        self.db.add.assert_not_called()

    def test_corrupted_generated_image_blocked(self):

        self.provider.result = replace(

            self.provider.result,

            image_bytes=b"not-a-valid-image",
        )

        with self.assertRaises(
            IllustrationValidationError
        ):

            self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.stored_files(),
            [],
        )

    # -------------------------------------------------
    # Context changes during generation
    # -------------------------------------------------

    def test_administrator_revoked_during_generation(self):

        self.persist_admin.side_effect = (
            StorybookAdministratorError(
                "Administrator access revoked."
            )
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate()

        self.assertEqual(
            self.provider.call_count,
            1,
        )

        self.db.add.assert_not_called()

        self.assertEqual(
            self.stored_files(),
            [],
        )

    def test_storybook_status_changed_during_generation(self):

        def change_status():

            self.version.status = "pending_review"

        self.provider.before_return = (
            change_status
        )

        with self.assertRaises(
            IllustrationContextChangedError
        ):

            self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

    def test_page_text_changed_during_generation(self):

        self.persist_context.return_value = (
            self.changed_context(

                page_text="Different educational content.",

            )
        )

        with self.assertRaises(
            IllustrationContextChangedError
        ):

            self.generate()

        self.db.add.assert_not_called()

        self.assertEqual(
            self.stored_files(),
            [],
        )

    def test_source_revoked_during_generation(self):

        self.persist_context.side_effect = (
            IllustrationContextError(
                "Knowledge source permissions revoked."
            )
        )

        with self.assertRaises(
            IllustrationContextError
        ):

            self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

    def test_source_revoked_after_media_storage(self):

        self.persist_context.side_effect = [

            self.context,

            IllustrationContextError(
                "Source permissions no longer valid."
            ),
        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(

            len(self.stored_files()),

            1,
        )

    # -------------------------------------------------
    # Storage and transaction failure handling
    # -------------------------------------------------

    def test_storage_failure_prevents_insertion(self):

        with patch.object(

            self.storage,

            "store_illustration",

            side_effect=MediaStorageError(
                "Simulated storage failure."
            ),

        ):

            with self.assertRaises(
                MediaStorageError
            ):

                self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertGreaterEqual(

            self.db.rollback.call_count,

            2,
        )

    def test_integrity_failure_prevents_insertion(self):

        with patch(

            f"{PERSISTENCE_MODULE}.verify_illustration_asset",

            side_effect=IllustrationIntegrityError(
                "Simulated integrity failure."
            ),

        ):

            with self.assertRaises(
                IllustrationIntegrityError
            ):

                self.generate()

        self.db.add.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertGreaterEqual(

            self.db.rollback.call_count,

            2,
        )

    def test_database_flush_failure_rolls_back(self):

        self.db.flush.side_effect = RuntimeError(
            "Simulated database failure."
        )

        with self.assertRaises(RuntimeError):

            self.generate()

        self.db.commit.assert_not_called()

        self.assertGreaterEqual(

            self.db.rollback.call_count,

            2,
        )

    def test_database_commit_failure_rolls_back(self):

        self.db.commit.side_effect = RuntimeError(
            "Simulated database commit failure."
        )

        with self.assertRaises(RuntimeError):

            self.generate()

        self.assertGreaterEqual(

            self.db.rollback.call_count,

            2,
        )

        # Stored file is preserved for safe
        # future orphan-file reconciliation.

        self.assertEqual(

            len(self.stored_files()),

            1,
        )

    # -------------------------------------------------
    # Locking and response safety
    # -------------------------------------------------

    def test_lifecycle_lock_reused_in_both_phases(self):

        self.generate()

        self.prepare_lock.assert_called_once_with(

            db=self.db,

            version_id=self.version_id,

            validate_dependencies=True,
        )

        self.persist_lock.assert_called_once_with(

            db=self.db,

            version_id=self.version_id,

            validate_dependencies=True,
        )

    def test_private_storage_metadata_not_exposed(self):

        response = self.generate()

        asset_data = (
            response.model_dump()["asset"]
        )

        for field in (

            "storage_key",

            "storage_backend",

            "prompt_snapshot",

            "image_bytes",
        ):

            self.assertNotIn(

                field,

                asset_data,
            )

    def test_provider_lifecycle_owned_by_caller(self):

        self.generate()

        self.assertFalse(
            self.provider.closed
        )

        self.provider.close()

        self.assertTrue(
            self.provider.closed
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)