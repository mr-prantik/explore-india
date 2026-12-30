import hashlib
import re

from enum import Enum
from pathlib import PurePosixPath


class MediaKeyError(ValueError):
    """Raised when a media storage key is invalid."""


class MediaKind(str, Enum):

    ILLUSTRATION = "illustrations"
    NARRATION = "narrations"


MEDIA_EXTENSIONS = {

    MediaKind.ILLUSTRATION: {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/webp": "webp",
    },

    MediaKind.NARRATION: {
        "audio/mpeg": "mp3",
        "audio/wav": "wav",
        "audio/ogg": "ogg",
    },
}


SHA256_PATTERN = re.compile(
    r"^[0-9a-f]{64}$"
)


def calculate_sha256(data: bytes) -> str:
    """Calculate the SHA-256 digest of media bytes."""

    if not isinstance(data, bytes):

        raise MediaKeyError(
            "Media data must be bytes."
        )

    if not data:

        raise MediaKeyError(
            "Media data cannot be empty."
        )

    return hashlib.sha256(data).hexdigest()


def validate_sha256(digest: str) -> str:
    """Validate a canonical lowercase SHA-256 digest."""

    if (
        not isinstance(digest, str)
        or SHA256_PATTERN.fullmatch(digest) is None
    ):

        raise MediaKeyError(
            "Invalid SHA-256 digest."
        )

    return digest


def normalize_media_kind(
    media_kind: MediaKind | str,
) -> MediaKind:

    try:

        return MediaKind(media_kind)

    except (ValueError, TypeError):

        raise MediaKeyError(
            "Unsupported media kind."
        ) from None


def build_media_key(
    media_kind: MediaKind | str,
    sha256_digest: str,
    content_type: str,
) -> str:
    """
    Construct a deterministic content-addressed key.

    Keys never use provider-supplied filenames
    or arbitrary user paths.
    """

    kind = normalize_media_kind(media_kind)

    digest = validate_sha256(
        sha256_digest
    )

    if not isinstance(content_type, str):

        raise MediaKeyError(
            "Invalid media content type."
        )

    extension = MEDIA_EXTENSIONS[kind].get(
        content_type
    )

    if extension is None:

        raise MediaKeyError(
            "Unsupported media content type."
        )

    key = PurePosixPath(
        kind.value,
        "sha256",
        digest[:2],
        f"{digest}.{extension}",
    )

    return key.as_posix()


def validate_media_key(
    key: str,
) -> str:
    """Validate the exact canonical storage key format."""

    if not isinstance(key, str) or not key:

        raise MediaKeyError(
            "Media key is required."
        )

    parts = key.split("/")

    if len(parts) != 4:

        raise MediaKeyError(
            "Invalid media key structure."
        )

    kind_name, algorithm, prefix, filename = parts

    kind = normalize_media_kind(
        kind_name
    )

    if algorithm != "sha256":

        raise MediaKeyError(
            "Unsupported media key algorithm."
        )

    digest, separator, extension = (
        filename.rpartition(".")
    )

    if not separator:

        raise MediaKeyError(
            "Media file extension is missing."
        )

    validate_sha256(digest)

    if prefix != digest[:2]:

        raise MediaKeyError(
            "Media key prefix does not match its digest."
        )

    if extension not in MEDIA_EXTENSIONS[kind].values():

        raise MediaKeyError(
            "Media file extension is not supported."
        )

    expected_key = (
        f"{kind.value}/sha256/"
        f"{digest[:2]}/{digest}.{extension}"
    )

    if key != expected_key:

        raise MediaKeyError(
            "Media key is not canonical."
        )

    return key