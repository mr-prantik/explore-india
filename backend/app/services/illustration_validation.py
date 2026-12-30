from dataclasses import dataclass, field

from io import BytesIO

from PIL import (
    Image,
    ImageFile,
    ImageOps,
    UnidentifiedImageError,
)

from app.services.ai.illustration_base import (
    IllustrationProviderResult,
)

from app.services.storybook_illustration_config import (
    ALLOWED_IMAGE_CONTENT_TYPES,
    MAX_IMAGE_BYTES,
    MAX_IMAGE_WIDTH,
    MAX_IMAGE_HEIGHT,
    MAX_IMAGE_PIXELS,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
)


NORMALIZED_CONTENT_TYPE = "image/png"

NORMALIZED_IMAGE_FORMAT = "PNG"

NORMALIZED_COLOR_MODE = "RGB"

BACKGROUND_COLOR = (255, 255, 255)


FORMAT_CONTENT_TYPES = {

    "PNG": "image/png",

    "JPEG": "image/jpeg",

    "WEBP": "image/webp",
}


ALLOWED_PIL_FORMATS = tuple(
    FORMAT_CONTENT_TYPES.keys()
)


class IllustrationValidationError(ValueError):
    """Raised when illustration image data is invalid."""


@dataclass(frozen=True)
class NormalizedIllustration:
    """
    Technically validated illustration.

    This does not represent administrator approval.
    """

    image_bytes: bytes = field(
        repr=False
    )

    content_type: str

    width: int

    height: int

    original_width: int

    original_height: int

    original_content_type: str

    @property
    def size_bytes(self) -> int:

        return len(
            self.image_bytes
        )


def validate_image_dimensions(
    width: int,
    height: int,
) -> None:

    if width <= 0 or height <= 0:

        raise IllustrationValidationError(
            "Image dimensions must be positive."
        )

    if width > MAX_IMAGE_WIDTH:

        raise IllustrationValidationError(
            "Image exceeds maximum permitted width."
        )

    if height > MAX_IMAGE_HEIGHT:

        raise IllustrationValidationError(
            "Image exceeds maximum permitted height."
        )

    if width * height > MAX_IMAGE_PIXELS:

        raise IllustrationValidationError(
            "Image exceeds maximum permitted pixel count."
        )


def validate_raw_image(
    image_bytes: bytes,
    declared_content_type: str,
) -> None:

    if not isinstance(
        image_bytes,
        bytes,
    ):

        raise IllustrationValidationError(
            "Image data must be bytes."
        )

    if not image_bytes:

        raise IllustrationValidationError(
            "Image data cannot be empty."
        )

    if len(image_bytes) > MAX_IMAGE_BYTES:

        raise IllustrationValidationError(
            "Image exceeds maximum permitted file size."
        )

    if (
        not isinstance(
            declared_content_type,
            str,
        )
        or declared_content_type
        not in ALLOWED_IMAGE_CONTENT_TYPES
    ):

        raise IllustrationValidationError(
            "Unsupported declared image content type."
        )


def validate_decoded_image(
    image: Image.Image,
    declared_content_type: str,
) -> None:

    actual_content_type = (
        FORMAT_CONTENT_TYPES.get(
            image.format
        )
    )

    if actual_content_type is None:

        raise IllustrationValidationError(
            "Unsupported actual image format."
        )

    if actual_content_type != declared_content_type:

        raise IllustrationValidationError(
            "Actual image format does not match "
            "the declared content type."
        )

    validate_image_dimensions(
        image.width,
        image.height,
    )

    if (
        getattr(image, "is_animated", False)
        or getattr(image, "n_frames", 1) != 1
    ):

        raise IllustrationValidationError(
            "Animated or multi-frame illustrations "
            "are not permitted."
        )


def convert_to_opaque_rgb(
    image: Image.Image,
) -> Image.Image:
    """
    Flatten transparency onto a white background.
    """

    with image.convert("RGBA") as rgba:

        with Image.new(
            "RGBA",
            rgba.size,
            (*BACKGROUND_COLOR, 255),
        ) as background:

            with Image.alpha_composite(
                background,
                rgba,
            ) as composite:

                return composite.convert(
                    NORMALIZED_COLOR_MODE
                )


def resize_to_target_canvas(
    image: Image.Image,
) -> Image.Image:
    """
    Resize proportionally without cropping,
    then center on the target-sized canvas.
    """

    scale = min(

        TARGET_IMAGE_WIDTH / image.width,

        TARGET_IMAGE_HEIGHT / image.height,
    )

    new_width = max(
        1,
        min(
            TARGET_IMAGE_WIDTH,
            round(image.width * scale),
        ),
    )

    new_height = max(
        1,
        min(
            TARGET_IMAGE_HEIGHT,
            round(image.height * scale),
        ),
    )

    with image.resize(

        (new_width, new_height),

        Image.Resampling.LANCZOS,

    ) as resized:

        canvas = Image.new(

            NORMALIZED_COLOR_MODE,

            (
                TARGET_IMAGE_WIDTH,
                TARGET_IMAGE_HEIGHT,
            ),

            BACKGROUND_COLOR,
        )

        x = (
            TARGET_IMAGE_WIDTH - new_width
        ) // 2

        y = (
            TARGET_IMAGE_HEIGHT - new_height
        ) // 2

        canvas.paste(
            resized,
            (x, y),
        )

        return canvas


def normalize_illustration(
    image_bytes: bytes,
    declared_content_type: str,
) -> NormalizedIllustration:
    """
    Decode and normalize untrusted illustration bytes.

    No filesystem writes, database writes,
    provider requests or approvals are performed.
    """

    validate_raw_image(
        image_bytes,
        declared_content_type,
    )

    if ImageFile.LOAD_TRUNCATED_IMAGES:

        raise IllustrationValidationError(
            "Unsafe Pillow truncated-image "
            "configuration detected."
        )

    try:

        # 1. Inspect and verify the encoded file.

        with Image.open(

            BytesIO(image_bytes),

            formats=ALLOWED_PIL_FORMATS,

        ) as image:

            validate_decoded_image(
                image,
                declared_content_type,
            )

            original_width = image.width

            original_height = image.height

            image.verify()

        # 2. Reopen after verification and decode pixels.

        with Image.open(

            BytesIO(image_bytes),

            formats=ALLOWED_PIL_FORMATS,

        ) as image:

            validate_decoded_image(
                image,
                declared_content_type,
            )

            image.load()

            # 3. Correct orientation.

            with ImageOps.exif_transpose(
                image
            ) as oriented:

                validate_image_dimensions(
                    oriented.width,
                    oriented.height,
                )

                # 4. Convert to opaque RGB.

                with convert_to_opaque_rgb(
                    oriented
                ) as rgb:

                    # 5. Resize to the target canvas.

                    with resize_to_target_canvas(
                        rgb
                    ) as normalized:

                        # 6. Encode the normalized pixels.

                        with BytesIO() as buffer:

                            normalized.save(

                                buffer,

                                format=(
                                    NORMALIZED_IMAGE_FORMAT
                                ),

                                compress_level=6,
                            )

                            normalized_bytes = (
                                buffer.getvalue()
                            )

        # 7. Verify normalized output size.

        if not normalized_bytes:

            raise IllustrationValidationError(
                "Normalized image is empty."
            )

        if len(normalized_bytes) > MAX_IMAGE_BYTES:

            raise IllustrationValidationError(
                "Normalized image exceeds "
                "maximum permitted file size."
            )

        # 8. Verify the final encoded image.

        with Image.open(

            BytesIO(normalized_bytes),

            formats=("PNG",),

        ) as output:

            if output.size != (
                TARGET_IMAGE_WIDTH,
                TARGET_IMAGE_HEIGHT,
            ):

                raise IllustrationValidationError(
                    "Normalized image dimensions "
                    "are incorrect."
                )

            if output.mode != NORMALIZED_COLOR_MODE:

                raise IllustrationValidationError(
                    "Normalized image color mode "
                    "is incorrect."
                )

            output.load()

        return NormalizedIllustration(

            image_bytes=normalized_bytes,

            content_type=NORMALIZED_CONTENT_TYPE,

            width=TARGET_IMAGE_WIDTH,

            height=TARGET_IMAGE_HEIGHT,

            original_width=original_width,

            original_height=original_height,

            original_content_type=(
                declared_content_type
            ),
        )

    except IllustrationValidationError:

        raise

    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):

        raise IllustrationValidationError(
            "Potential image decompression bomb detected."
        ) from None

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        RuntimeError,
    ):

        raise IllustrationValidationError(
            "Image is corrupted, unsupported "
            "or could not be decoded."
        ) from None


def normalize_provider_illustration(
    result: IllustrationProviderResult,
) -> NormalizedIllustration:
    """
    Normalize an image returned by an AI provider.
    """

    if not isinstance(
        result,
        IllustrationProviderResult,
    ):

        raise IllustrationValidationError(
            "Valid illustration provider result required."
        )

    return normalize_illustration(

        image_bytes=result.image_bytes,

        declared_content_type=result.content_type,
    )