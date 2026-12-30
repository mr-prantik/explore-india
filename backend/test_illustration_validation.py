import unittest

from datetime import datetime, timezone

from io import BytesIO

from unittest.mock import patch

from PIL import (
    Image,
    ImageFile,
    features,
)

from PIL.PngImagePlugin import PngInfo

from app.services.ai.illustration_base import (
    IllustrationProviderResult,
)

from app.services.illustration_validation import (
    IllustrationValidationError,
    NormalizedIllustration,
    normalize_illustration,
    normalize_provider_illustration,
    validate_image_dimensions,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_WIDTH,
    MAX_IMAGE_HEIGHT,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
)


class TestIllustrationValidation(unittest.TestCase):

    def create_image(
        self,
        width=1024,
        height=768,
        image_format="PNG",
        mode="RGB",
        color="red",
        **save_options,
    ):

        with BytesIO() as buffer:

            with Image.new(

                mode,

                (width, height),

                color,

            ) as image:

                image.save(

                    buffer,

                    format=image_format,

                    **save_options,
                )

            return buffer.getvalue()

    def normalize_png(self):

        return normalize_illustration(

            self.create_image(),

            "image/png",
        )

    def test_valid_png(self):

        result = self.normalize_png()

        self.assertIsInstance(
            result,
            NormalizedIllustration,
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    def test_valid_jpeg_conversion(self):

        data = self.create_image(
            image_format="JPEG"
        )

        result = normalize_illustration(
            data,
            "image/jpeg",
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    @unittest.skipUnless(
        features.check("webp"),
        "Pillow WebP support unavailable.",
    )
    def test_valid_webp_conversion(self):

        data = self.create_image(
            image_format="WEBP"
        )

        result = normalize_illustration(
            data,
            "image/webp",
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    def test_normalized_dimensions(self):

        data = self.create_image(
            width=1200,
            height=900,
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        self.assertEqual(
            result.width,
            TARGET_IMAGE_WIDTH,
        )

        self.assertEqual(
            result.height,
            TARGET_IMAGE_HEIGHT,
        )

        with Image.open(
            BytesIO(result.image_bytes)
        ) as image:

            self.assertEqual(
                image.size,
                (1024, 768),
            )

    def test_square_image_padded_without_cropping(self):

        data = self.create_image(
            width=800,
            height=800,
            color="red",
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        with Image.open(
            BytesIO(result.image_bytes)
        ) as image:

            self.assertEqual(

                image.getpixel((0, 384)),

                (255, 255, 255),
            )

            self.assertEqual(

                image.getpixel((512, 384)),

                (255, 0, 0),
            )

    def test_transparency_flattened(self):

        data = self.create_image(

            mode="RGBA",

            color=(255, 0, 0, 0),
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        with Image.open(
            BytesIO(result.image_bytes)
        ) as image:

            self.assertEqual(
                image.mode,
                "RGB",
            )

            self.assertEqual(
                image.getpixel((512, 384)),
                (255, 255, 255),
            )

    def test_grayscale_converted_to_rgb(self):

        data = self.create_image(

            mode="L",

            color=128,
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        with Image.open(
            BytesIO(result.image_bytes)
        ) as image:

            self.assertEqual(
                image.mode,
                "RGB",
            )

    def test_text_metadata_not_copied(self):

        metadata = PngInfo()

        metadata.add_text(
            "Comment",
            "Private simulated metadata",
        )

        data = self.create_image(
            pnginfo=metadata
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        with Image.open(
            BytesIO(result.image_bytes)
        ) as image:

            self.assertNotIn(
                "Comment",
                image.info,
            )

    def test_original_dimensions_preserved_as_metadata(self):

        data = self.create_image(
            width=1200,
            height=900,
        )

        result = normalize_illustration(
            data,
            "image/png",
        )

        self.assertEqual(
            result.original_width,
            1200,
        )

        self.assertEqual(
            result.original_height,
            900,
        )

    def test_empty_image_blocked(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                b"",
                "image/png",
            )

    def test_invalid_byte_type(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                "not-image-bytes",
                "image/png",
            )

    def test_corrupted_image_blocked(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                b"not-a-real-image",
                "image/png",
            )

    def test_truncated_image_blocked(self):

        data = self.create_image()

        truncated = data[:len(data) // 2]

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                truncated,
                "image/png",
            )

    def test_content_type_mismatch_blocked(self):

        data = self.create_image(
            image_format="JPEG"
        )

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                data,
                "image/png",
            )

    def test_svg_blocked(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(

                b"<svg></svg>",

                "image/svg+xml",
            )

    def test_gif_image_blocked(self):

        data = self.create_image(
            image_format="GIF"
        )

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                data,
                "image/png",
            )

    def test_animated_png_blocked(self):

        with BytesIO() as buffer:

            with Image.new(
                "RGB",
                (64, 64),
                "red",
            ) as frame_one:

                with Image.new(
                    "RGB",
                    (64, 64),
                    "blue",
                ) as frame_two:

                    frame_one.save(

                        buffer,

                        format="PNG",

                        save_all=True,

                        append_images=[
                            frame_two
                        ],

                        duration=100,

                        loop=0,
                    )

            data = buffer.getvalue()

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                data,
                "image/png",
            )

    def test_oversized_file_blocked(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(

                b"x" * (
                    MAX_IMAGE_BYTES + 1
                ),

                "image/png",
            )

    def test_oversized_width_blocked(self):

        data = self.create_image(

            width=MAX_IMAGE_WIDTH + 1,

            height=100,
        )

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                data,
                "image/png",
            )

    def test_oversized_height_blocked(self):

        data = self.create_image(

            width=100,

            height=MAX_IMAGE_HEIGHT + 1,
        )

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_illustration(
                data,
                "image/png",
            )

    def test_invalid_dimension_values(self):

        for width, height in (

            (0, 100),

            (100, 0),

            (-1, 100),

        ):

            with self.subTest(
                width=width,
                height=height,
            ):

                with self.assertRaises(
                    IllustrationValidationError
                ):

                    validate_image_dimensions(
                        width,
                        height,
                    )

    def test_normalized_file_size(self):

        result = self.normalize_png()

        self.assertGreater(
            result.size_bytes,
            0,
        )

        self.assertLessEqual(
            result.size_bytes,
            MAX_IMAGE_BYTES,
        )

    def test_provider_result_normalization(self):

        provider_result = IllustrationProviderResult(

            image_bytes=self.create_image(),

            content_type="image/png",

            provider_name="test-provider",

            model_name="test-model",

            generated_at=datetime.now(
                timezone.utc
            ),
        )

        result = normalize_provider_illustration(
            provider_result
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    def test_invalid_provider_result_blocked(self):

        with self.assertRaises(
            IllustrationValidationError
        ):

            normalize_provider_illustration(
                {"image_bytes": b"invalid"}
            )

    def test_unsafe_truncated_image_setting_blocked(self):

        data = self.create_image()

        with patch.object(

            ImageFile,

            "LOAD_TRUNCATED_IMAGES",

            True,

        ):

            with self.assertRaises(
                IllustrationValidationError
            ):

                normalize_illustration(
                    data,
                    "image/png",
                )


if __name__ == "__main__":

    unittest.main(verbosity=2)