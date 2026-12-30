import tempfile
import unittest
import uuid

from datetime import datetime, timezone

from io import BytesIO

from pathlib import Path

from PIL import Image

from app.models import IllustrationAsset

from app.services.media.config import (
    MediaSettings,
)

from app.services.media.storage import (
    LocalMediaStorage,
)

from app.services.media.keys import (
    MediaKind,
    build_media_key,
    calculate_sha256,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationSupportingFact,
    build_illustration_prompt,
)

from app.services.illustration_validation import (
    normalize_illustration,
)

from app.services.illustration_integrity import (
    IllustrationIntegrityError,
    VerifiedIllustrationAsset,
    validate_asset_metadata,
    validate_illustration_context,
    validate_stored_image,
    read_verified_illustration,
    verify_illustration_asset,
)


class TestIllustrationIntegrity(unittest.TestCase):

    def setUp(self):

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

        self.context = IllustrationPageContext(

            storybook_id=uuid.uuid4(),

            story_version_id=uuid.uuid4(),

            story_page_id=uuid.uuid4(),

            destination_id=uuid.uuid4(),

            category_id=uuid.uuid4(),

            destination_name="Rajasthan",

            category_name="Geography",

            age_band="4-6",

            language_code="en",

            page_number=1,

            page_text=(
                "Our magical train visits Rajasthan."
            ),

            illustration_prompt=(
                "A colourful magical train."
            ),

            supporting_facts=(

                IllustrationSupportingFact(

                    fact_id=uuid.uuid4(),

                    knowledge_source_id=uuid.uuid4(),

                    fact_fingerprint="a" * 64,

                    fact_text=(
                        "Rajasthan is a state in India."
                    ),

                ),

            ),
        )

        self.prompt = build_illustration_prompt(
            self.context
        )

        with BytesIO() as buffer:

            with Image.new(

                "RGB",

                (1024, 768),

                "red",

            ) as image:

                image.save(
                    buffer,
                    format="PNG",
                )

            raw_data = buffer.getvalue()

        self.normalized = normalize_illustration(

            raw_data,

            "image/png",
        )

        self.stored = (
            self.storage.store_illustration(
                self.normalized
            )
        )

        self.asset = IllustrationAsset(

            id=uuid.uuid4(),

            story_page_id=self.context.story_page_id,

            storage_backend=self.stored.storage_backend,

            storage_key=self.stored.storage_key,

            sha256_digest=self.stored.sha256_digest,

            content_type=self.stored.content_type,

            size_bytes=self.stored.size_bytes,

            width=self.normalized.width,

            height=self.normalized.height,

            provider_name="test-provider",

            model_name="test-model",

            prompt_snapshot=self.prompt.prompt,

            page_context_fingerprint=(
                self.prompt.page_context_fingerprint
            ),

            config_version=self.prompt.config_version,

            review_status="pending",

            is_attached=False,

            generated_at=datetime.now(timezone.utc),

            created_at=datetime.now(timezone.utc),
        )

    def verify_asset(self):

        return verify_illustration_asset(

            asset=self.asset,

            context=self.context,

            storage=self.storage,
        )

    def physical_path(self):

        return self.root.joinpath(
            *self.asset.storage_key.split("/")
        )

    def changed_context(
        self,
        **overrides,
    ):

        data = self.context.model_dump()

        data.update(
            overrides
        )

        return IllustrationPageContext(
            **data
        )

    def test_valid_asset_integrity(self):

        result = self.verify_asset()

        self.assertIsInstance(

            result,

            VerifiedIllustrationAsset,
        )

        self.assertEqual(

            result.asset_id,

            self.asset.id,
        )

    def test_verified_bytes_match_original(self):

        result = self.verify_asset()

        self.assertEqual(

            result.image_bytes,

            self.normalized.image_bytes,
        )

    def test_pending_asset_can_be_verified(self):

        self.verify_asset()

        self.assertEqual(

            self.asset.review_status,

            "pending",
        )

        self.assertFalse(
            self.asset.is_attached
        )

    def test_invalid_backend_blocked(self):

        self.asset.storage_backend = "unknown"

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_invalid_sha256_blocked(self):

        self.asset.sha256_digest = "invalid"

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_wrong_storage_key_blocked(self):

        self.asset.storage_key = build_media_key(

            MediaKind.ILLUSTRATION,

            "f" * 64,

            "image/png",
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_invalid_content_type_blocked(self):

        self.asset.content_type = "image/jpeg"

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_invalid_dimensions_blocked(self):

        self.asset.width = 999

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_invalid_size_blocked(self):

        self.asset.size_bytes = 0

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_outdated_config_version_blocked(self):

        self.asset.config_version += 1

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_wrong_page_association_blocked(self):

        self.asset.story_page_id = uuid.uuid4()

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_changed_page_text_blocked(self):

        self.context = self.changed_context(

            page_text="A different educational story.",

        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_changed_illustration_guidance_blocked(self):

        self.context = self.changed_context(

            illustration_prompt="A completely different scene.",

        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_changed_supporting_fact_blocked(self):

        fact = (
            self.context.supporting_facts[0]
            .model_dump()
        )

        fact["fact_fingerprint"] = "b" * 64

        self.context = self.changed_context(

            supporting_facts=(
                IllustrationSupportingFact(
                    **fact
                ),
            ),

        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_modified_prompt_snapshot_blocked(self):

        self.asset.prompt_snapshot = (
            "Modified prompt."
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_modified_context_fingerprint_blocked(self):

        self.asset.page_context_fingerprint = (
            "c" * 64
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_missing_file_blocked(self):

        self.physical_path().unlink()

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_corrupted_file_blocked(self):

        path = self.physical_path()

        data = bytearray(
            path.read_bytes()
        )

        data[len(data) // 2] ^= 1

        path.write_bytes(
            bytes(data)
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            self.verify_asset()

    def test_invalid_image_even_with_matching_hash(self):

        data = b"not-a-real-png-image"

        self.asset.sha256_digest = (
            calculate_sha256(data)
        )

        self.asset.size_bytes = len(data)

        self.asset.storage_key = build_media_key(

            MediaKind.ILLUSTRATION,

            self.asset.sha256_digest,

            "image/png",
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            validate_stored_image(

                self.asset,

                data,
            )

    def test_non_rgb_png_blocked(self):

        with BytesIO() as buffer:

            with Image.new(

                "RGBA",

                (1024, 768),

                (255, 0, 0, 100),

            ) as image:

                image.save(
                    buffer,
                    format="PNG",
                )

            data = buffer.getvalue()

        self.asset.sha256_digest = (
            calculate_sha256(data)
        )

        self.asset.size_bytes = len(data)

        self.asset.storage_key = build_media_key(

            MediaKind.ILLUSTRATION,

            self.asset.sha256_digest,

            "image/png",
        )

        with self.assertRaises(
            IllustrationIntegrityError
        ):

            validate_stored_image(

                self.asset,

                data,
            )

    def test_file_only_integrity(self):

        result = read_verified_illustration(

            self.asset,

            self.storage,
        )

        self.assertEqual(

            result,

            self.normalized.image_bytes,
        )

    def test_valid_context_verification(self):

        result = validate_illustration_context(

            self.asset,

            self.context,
        )

        self.assertEqual(

            result.page_context_fingerprint,

            self.asset.page_context_fingerprint,
        )

    def test_no_review_state_modification(self):

        original_status = self.asset.review_status

        original_attachment = self.asset.is_attached

        self.verify_asset()

        self.assertEqual(

            self.asset.review_status,

            original_status,
        )

        self.assertEqual(

            self.asset.is_attached,

            original_attachment,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)