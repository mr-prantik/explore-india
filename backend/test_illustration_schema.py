import unittest
import uuid

from datetime import datetime, timezone
from types import SimpleNamespace

from pydantic import ValidationError

from app.schemas.illustration import (
    IllustrationGenerationRequest,
    IllustrationAssetResponse,
    IllustrationGenerationResponse,
)


class TestIllustrationSchema(unittest.TestCase):

    def setUp(self):

        self.now = datetime.now(timezone.utc)

        self.page_id = uuid.uuid4()

        self.asset_id = uuid.uuid4()

        self.reviewer_id = uuid.uuid4()

    def valid_asset_data(self):

        return {

            "id": self.asset_id,

            "story_page_id": self.page_id,

            "sha256_digest": "a" * 64,

            "content_type": "image/png",

            "size_bytes": 100_000,

            "width": 1024,

            "height": 768,

            "provider_name": "test-provider",

            "model_name": "test-image-model",

            "page_context_fingerprint": "b" * 64,

            "config_version": 1,

            "alt_text": "A colourful magical train.",

            "review_status": "pending",

            "reviewed_by": None,

            "reviewed_at": None,

            "review_notes": None,

            "is_attached": False,

            "generated_at": self.now,

            "created_at": self.now,
        }

    def approved_asset_data(self):

        data = self.valid_asset_data()

        data.update({

            "review_status": "approved",

            "reviewed_by": self.reviewer_id,

            "reviewed_at": self.now,

            "review_notes": (
                "Illustration verified successfully."
            ),
        })

        return data

    # -------------------------------------------------
    # Generation request tests
    # -------------------------------------------------

    def test_valid_generation_request(self):

        request = IllustrationGenerationRequest(
            story_page_id=str(self.page_id)
        )

        self.assertEqual(
            request.story_page_id,
            self.page_id,
        )

    def test_invalid_page_uuid(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationRequest(
                story_page_id="invalid-uuid"
            )

    def test_missing_page_id(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationRequest()

    def test_arbitrary_prompt_blocked(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationRequest(
                story_page_id=self.page_id,
                prompt="Uncontrolled user prompt",
            )

    def test_backend_field_spoofing_blocked(self):

        protected_fields = {

            "review_status": "approved",

            "reviewed_by": str(self.reviewer_id),

            "is_attached": True,

            "storage_key": "../image.png",

            "sha256_digest": "a" * 64,

            "provider_name": "untrusted-provider",

            "model_name": "untrusted-model",

            "age_band": "4-6",

            "width": 4096,

            "height": 4096,
        }

        for name, value in protected_fields.items():

            with self.subTest(field=name):

                with self.assertRaises(ValidationError):

                    IllustrationGenerationRequest(
                        story_page_id=self.page_id,
                        **{name: value},
                    )

    # -------------------------------------------------
    # Asset metadata tests
    # -------------------------------------------------

    def test_valid_pending_asset(self):

        asset = IllustrationAssetResponse(
            **self.valid_asset_data()
        )

        self.assertEqual(
            asset.review_status,
            "pending",
        )

        self.assertFalse(
            asset.is_attached
        )

    def test_valid_approved_asset(self):

        asset = IllustrationAssetResponse(
            **self.approved_asset_data()
        )

        self.assertEqual(
            asset.review_status,
            "approved",
        )

    def test_valid_attached_asset(self):

        data = self.approved_asset_data()

        data["is_attached"] = True

        asset = IllustrationAssetResponse(
            **data
        )

        self.assertTrue(
            asset.is_attached
        )

    def test_invalid_sha256(self):

        for digest in (
            "abc",
            "g" * 64,
            "A" * 64,
            "a" * 65,
        ):

            with self.subTest(digest=digest):

                data = self.valid_asset_data()

                data["sha256_digest"] = digest

                with self.assertRaises(ValidationError):

                    IllustrationAssetResponse(
                        **data
                    )

    def test_invalid_context_fingerprint(self):

        data = self.valid_asset_data()

        data["page_context_fingerprint"] = "invalid"

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_unsupported_content_type(self):

        data = self.valid_asset_data()

        data["content_type"] = "image/svg+xml"

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_invalid_file_size(self):

        for size in (
            0,
            -1,
            5_242_881,
            "100000",
            True,
        ):

            with self.subTest(size=size):

                data = self.valid_asset_data()

                data["size_bytes"] = size

                with self.assertRaises(ValidationError):

                    IllustrationAssetResponse(
                        **data
                    )

    def test_invalid_image_dimensions(self):

        for width, height in (
            (0, 768),
            (1024, 0),
            (2049, 768),
            (1024, 2049),
            ("1024", 768),
        ):

            with self.subTest(
                width=width,
                height=height,
            ):

                data = self.valid_asset_data()

                data["width"] = width

                data["height"] = height

                with self.assertRaises(ValidationError):

                    IllustrationAssetResponse(
                        **data
                    )

    def test_invalid_config_version(self):

        data = self.valid_asset_data()

        data["config_version"] = 0

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_invalid_review_status(self):

        data = self.valid_asset_data()

        data["review_status"] = "published"

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_pending_asset_attachment_blocked(self):

        data = self.valid_asset_data()

        data["is_attached"] = True

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_rejected_asset_attachment_blocked(self):

        data = self.approved_asset_data()

        data["review_status"] = "rejected"

        data["is_attached"] = True

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_non_boolean_attachment_blocked(self):

        data = self.valid_asset_data()

        data["is_attached"] = "false"

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_missing_review_timestamp(self):

        data = self.approved_asset_data()

        data["reviewed_at"] = None

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_empty_review_notes(self):

        data = self.approved_asset_data()

        data["review_notes"] = "   "

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_naive_generation_timestamp_blocked(self):

        data = self.valid_asset_data()

        data["generated_at"] = (
            self.now.replace(tzinfo=None)
        )

        with self.assertRaises(ValidationError):

            IllustrationAssetResponse(
                **data
            )

    def test_private_storage_metadata_not_exposed(self):

        data = self.valid_asset_data()

        data.update({

            "storage_key": (
                "illustrations/sha256/private/image.png"
            ),

            "storage_backend": "local",

            "prompt_snapshot": "Internal generation prompt",

            "filesystem_path": "private/media/image.png",
        })

        asset = IllustrationAssetResponse.model_validate(
            SimpleNamespace(**data)
        )

        response = asset.model_dump()

        for field in (
            "storage_key",
            "storage_backend",
            "prompt_snapshot",
            "filesystem_path",
        ):

            self.assertNotIn(
                field,
                response,
            )

    # -------------------------------------------------
    # Generation response tests
    # -------------------------------------------------

    def test_valid_generation_response(self):

        response = IllustrationGenerationResponse(
            asset=self.valid_asset_data()
        )

        self.assertEqual(
            response.status,
            "generated_candidate",
        )

        self.assertTrue(
            response.requires_human_review
        )

    def test_generated_asset_cannot_be_approved(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationResponse(
                asset=self.approved_asset_data()
            )

    def test_generated_asset_cannot_be_attached(self):

        data = self.approved_asset_data()

        data["is_attached"] = True

        with self.assertRaises(ValidationError):

            IllustrationGenerationResponse(
                asset=data
            )

    def test_generated_asset_cannot_have_reviewer(self):

        data = self.valid_asset_data()

        data["reviewed_by"] = self.reviewer_id

        with self.assertRaises(ValidationError):

            IllustrationGenerationResponse(
                asset=data
            )

    def test_human_review_cannot_be_disabled(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationResponse(
                asset=self.valid_asset_data(),
                requires_human_review=False,
            )

    def test_invalid_generation_status(self):

        with self.assertRaises(ValidationError):

            IllustrationGenerationResponse(
                status="published",
                asset=self.valid_asset_data(),
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)