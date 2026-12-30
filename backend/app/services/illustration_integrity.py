import hmac

from dataclasses import dataclass, field

from io import BytesIO

from uuid import UUID

from PIL import Image, ImageFile

from app.models.illustration_asset import (
    IllustrationAsset,
)

from app.services.media.keys import (
    MediaKind,
    MediaKeyError,
    build_media_key,
    calculate_sha256,
    validate_sha256,
    validate_media_key,
)

from app.services.media.storage import (
    LocalMediaStorage,
    MediaStorageError,
    get_media_storage,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationPromptResult,
    build_illustration_prompt,
)

from app.services.illustration_validation import (
    NORMALIZED_COLOR_MODE,
    NORMALIZED_CONTENT_TYPE,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
    ILLUSTRATION_CONFIG_VERSION,
)


class IllustrationIntegrityError(ValueError):
    """Raised when an illustration fails integrity checks."""


@dataclass(frozen=True)
class VerifiedIllustrationAsset:
    """
    Illustration with verified file and context integrity.

    Verification does not constitute administrator
    approval or publication authorization.
    """

    asset_id: UUID

    story_page_id: UUID

    storage_key: str

    sha256_digest: str

    page_context_fingerprint: str

    content_type: str

    size_bytes: int

    width: int

    height: int

    image_bytes: bytes = field(
        repr=False
    )


def validate_asset_metadata(
    asset: IllustrationAsset,
) -> None:
    """
    Validate immutable illustration storage metadata.
    """

    if not isinstance(
        asset,
        IllustrationAsset,
    ):

        raise IllustrationIntegrityError(
            "Valid illustration asset required."
        )

    if not isinstance(
        asset.id,
        UUID,
    ):

        raise IllustrationIntegrityError(
            "Illustration asset identifier is invalid."
        )

    if not isinstance(
        asset.story_page_id,
        UUID,
    ):

        raise IllustrationIntegrityError(
            "Illustration page identifier is invalid."
        )

    if asset.storage_backend != "local":

        raise IllustrationIntegrityError(
            "Unsupported illustration storage backend."
        )

    if asset.content_type != NORMALIZED_CONTENT_TYPE:

        raise IllustrationIntegrityError(
            "Invalid illustration content type."
        )

    if (
        type(asset.size_bytes) is not int
        or asset.size_bytes <= 0
        or asset.size_bytes > MAX_IMAGE_BYTES
    ):

        raise IllustrationIntegrityError(
            "Invalid illustration file size."
        )

    if (
        type(asset.width) is not int
        or asset.width != TARGET_IMAGE_WIDTH
    ):

        raise IllustrationIntegrityError(
            "Invalid illustration width."
        )

    if (
        type(asset.height) is not int
        or asset.height != TARGET_IMAGE_HEIGHT
    ):

        raise IllustrationIntegrityError(
            "Invalid illustration height."
        )

    if (
        type(asset.config_version) is not int
        or asset.config_version
        != ILLUSTRATION_CONFIG_VERSION
    ):

        raise IllustrationIntegrityError(
            "Illustration configuration version "
            "is outdated or invalid."
        )

    if (
        not isinstance(asset.prompt_snapshot, str)
        or not asset.prompt_snapshot.strip()
    ):

        raise IllustrationIntegrityError(
            "Illustration generation prompt is missing."
        )

    metadata_fields = (

        (
            asset.provider_name,
            "Provider name",
            100,
        ),

        (
            asset.model_name,
            "Model name",
            200,
        ),
    )

    for value, label, maximum in metadata_fields:

        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > maximum
        ):

            raise IllustrationIntegrityError(
                f"Invalid illustration {label.lower()}."
            )

    try:

        validate_sha256(
            asset.sha256_digest
        )

        validate_sha256(
            asset.page_context_fingerprint
        )

        validate_media_key(
            asset.storage_key
        )

        expected_storage_key = build_media_key(

            MediaKind.ILLUSTRATION,

            asset.sha256_digest,

            asset.content_type,
        )

    except MediaKeyError:

        raise IllustrationIntegrityError(
            "Invalid illustration hash or storage key."
        ) from None

    if asset.storage_key != expected_storage_key:

        raise IllustrationIntegrityError(
            "Illustration storage key does not match "
            "its content hash."
        )


def validate_illustration_context(
    asset: IllustrationAsset,
    context: IllustrationPageContext,
) -> IllustrationPromptResult:
    """
    Rebuild the generation context and ensure the
    illustration still matches the storybook page.

    The supplied context must come from the trusted
    database context-loading workflow.
    """

    validate_asset_metadata(
        asset
    )

    if not isinstance(
        context,
        IllustrationPageContext,
    ):

        raise IllustrationIntegrityError(
            "Valid illustration page context required."
        )

    if asset.story_page_id != context.story_page_id:

        raise IllustrationIntegrityError(
            "Illustration belongs to a different page."
        )

    current_prompt = build_illustration_prompt(
        context
    )

    if not hmac.compare_digest(

        asset.page_context_fingerprint,

        current_prompt.page_context_fingerprint,
    ):

        raise IllustrationIntegrityError(
            "Illustration generation context "
            "has changed."
        )

    if asset.prompt_snapshot != current_prompt.prompt:

        raise IllustrationIntegrityError(
            "Illustration prompt snapshot "
            "does not match current generation context."
        )

    if asset.config_version != current_prompt.config_version:

        raise IllustrationIntegrityError(
            "Illustration configuration has changed."
        )

    return current_prompt


def validate_stored_image(
    asset: IllustrationAsset,
    image_bytes: bytes,
) -> None:
    """
    Independently verify stored image bytes against
    illustration database metadata.
    """

    validate_asset_metadata(
        asset
    )

    if not isinstance(
        image_bytes,
        bytes,
    ):

        raise IllustrationIntegrityError(
            "Stored image data must be bytes."
        )

    if len(image_bytes) != asset.size_bytes:

        raise IllustrationIntegrityError(
            "Stored illustration size does not match."
        )

    actual_digest = calculate_sha256(
        image_bytes
    )

    if not hmac.compare_digest(

        actual_digest,

        asset.sha256_digest,
    ):

        raise IllustrationIntegrityError(
            "Stored illustration SHA-256 does not match."
        )

    if ImageFile.LOAD_TRUNCATED_IMAGES:

        raise IllustrationIntegrityError(
            "Unsafe truncated-image configuration."
        )

    try:

        with Image.open(

            BytesIO(image_bytes),

            formats=("PNG",),

        ) as image:

            validate_decoded_image_metadata(

                asset,

                image,
            )

            image.verify()

        # Reopen after verification to decode pixels.

        with Image.open(

            BytesIO(image_bytes),

            formats=("PNG",),

        ) as image:

            validate_decoded_image_metadata(

                asset,

                image,
            )

            image.load()

    except IllustrationIntegrityError:

        raise

    except (
        OSError,
        ValueError,
        SyntaxError,
        RuntimeError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):

        raise IllustrationIntegrityError(
            "Stored illustration is not a valid "
            "normalized PNG image."
        ) from None


def validate_decoded_image_metadata(
    asset: IllustrationAsset,
    image: Image.Image,
) -> None:

    if image.format != "PNG":

        raise IllustrationIntegrityError(
            "Stored illustration has an invalid format."
        )

    if image.size != (
        asset.width,
        asset.height,
    ):

        raise IllustrationIntegrityError(
            "Stored illustration dimensions do not match."
        )

    if image.mode != NORMALIZED_COLOR_MODE:

        raise IllustrationIntegrityError(
            "Stored illustration has an invalid color mode."
        )

    if (
        getattr(image, "is_animated", False)
        or getattr(image, "n_frames", 1) != 1
    ):

        raise IllustrationIntegrityError(
            "Animated illustration files are not permitted."
        )


def read_verified_illustration(
    asset: IllustrationAsset,
    storage: LocalMediaStorage | None = None,
) -> bytes:
    """
    Read an illustration and verify its file integrity.

    This function does not check page-context freshness
    and does not authorize access.
    """

    validate_asset_metadata(
        asset
    )

    if storage is None:

        storage = get_media_storage()

    try:

        image_bytes = storage.read_illustration(

            storage_key=asset.storage_key,

            expected_sha256=asset.sha256_digest,

            expected_size_bytes=asset.size_bytes,
        )

    except MediaStorageError as exc:

        raise IllustrationIntegrityError(
            "Stored illustration is missing, "
            "unreadable or failed integrity verification."
        ) from exc

    validate_stored_image(

        asset,

        image_bytes,
    )

    return image_bytes


def verify_illustration_asset(
    asset: IllustrationAsset,
    context: IllustrationPageContext,
    storage: LocalMediaStorage | None = None,
) -> VerifiedIllustrationAsset:
    """
    Verify both the stored illustration file and
    its generation context.

    No database writes or review-state changes.
    """

    validate_illustration_context(

        asset,

        context,
    )

    image_bytes = read_verified_illustration(

        asset,

        storage,
    )

    return VerifiedIllustrationAsset(

        asset_id=asset.id,

        story_page_id=asset.story_page_id,

        storage_key=asset.storage_key,

        sha256_digest=asset.sha256_digest,

        page_context_fingerprint=(
            asset.page_context_fingerprint
        ),

        content_type=asset.content_type,

        size_bytes=asset.size_bytes,

        width=asset.width,

        height=asset.height,

        image_bytes=image_bytes,
    )