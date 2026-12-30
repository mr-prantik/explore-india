import os
import stat
import tempfile

from dataclasses import dataclass

from pathlib import Path

from app.services.media.config import (
    BACKEND_DIR,
    MediaSettings,
    get_media_settings,
    resolve_media_root,
)

from app.services.media.keys import (
    MediaKind,
    MediaKeyError,
    build_media_key,
    calculate_sha256,
    validate_media_key,
    validate_sha256,
)

from app.services.illustration_validation import (
    NormalizedIllustration,
    NORMALIZED_CONTENT_TYPE,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_WIDTH,
    TARGET_IMAGE_HEIGHT,
)


class MediaStorageError(RuntimeError):
    """Raised when private media storage fails."""


class MediaNotFoundError(MediaStorageError):
    """Raised when the requested media file is absent."""


class MediaIntegrityError(MediaStorageError):
    """Raised when stored media fails integrity checks."""


class MediaStorageSecurityError(MediaStorageError):
    """Raised when an unsafe media path is detected."""


@dataclass(frozen=True)
class StoredMedia:

    storage_backend: str

    storage_key: str

    sha256_digest: str

    content_type: str

    size_bytes: int


class LocalMediaStorage:
    """
    Private content-addressed local media storage.

    The configured storage directory must be writable
    only by trusted application and administrative
    operating-system accounts.
    """

    def __init__(
        self,
        settings: MediaSettings | None = None,
    ):

        if settings is None:

            settings = get_media_settings()

        if settings.MEDIA_STORAGE_BACKEND != "local":

            raise MediaStorageError(
                "Local media storage requires "
                "the local storage backend."
            )

        configured_root = settings.MEDIA_ROOT

        if not configured_root.is_absolute():

            configured_root = (
                BACKEND_DIR / configured_root
            )

        configured_root = Path(
            os.path.abspath(configured_root)
        )

        self.root = resolve_media_root(
            settings
        )

        try:

            self.validate_directory_chain(
                configured_root
            )

            self.validate_directory_chain(
                self.root
            )

        except FileNotFoundError:

            raise MediaStorageError(
                "Private media root does not exist."
            ) from None

    @staticmethod
    def is_unsafe_link(
        file_stat,
    ) -> bool:
        """
        Detect symbolic links and Windows reparse points.
        """

        if stat.S_ISLNK(
            file_stat.st_mode
        ):

            return True

        attributes = getattr(

            file_stat,

            "st_file_attributes",

            0,
        )

        reparse_flag = getattr(

            stat,

            "FILE_ATTRIBUTE_REPARSE_POINT",

            0x400,
        )

        return bool(
            attributes & reparse_flag
        )

    @classmethod
    def validate_directory(
        cls,
        path: Path,
    ) -> None:

        information = path.lstat()

        if cls.is_unsafe_link(
            information
        ):

            raise MediaStorageSecurityError(
                "Symbolic links and reparse points "
                "are not permitted in media storage."
            )

        if not stat.S_ISDIR(
            information.st_mode
        ):

            raise MediaStorageSecurityError(
                "Media directory is not a real directory."
            )

    @classmethod
    def validate_directory_chain(
        cls,
        path: Path,
    ) -> None:

        directories = (

            *reversed(path.parents),

            path,
        )

        for directory in directories:

            cls.validate_directory(
                directory
            )

    def resolve_storage_path(
        self,
        storage_key: str,
        create_directories: bool = False,
    ) -> Path:
        """
        Resolve a canonical storage key beneath the
        configured private media root.
        """

        try:

            validate_media_key(
                storage_key
            )

        except MediaKeyError:

            raise MediaStorageSecurityError(
                "Invalid media storage key."
            ) from None

        self.validate_directory_chain(
            self.root
        )

        parts = storage_key.split("/")

        current = self.root

        for component in parts[:-1]:

            current = current / component

            if create_directories:

                current.mkdir(

                    mode=0o700,

                    exist_ok=True,
                )

            self.validate_directory(
                current
            )

        output = current / parts[-1]

        if not output.is_relative_to(
            self.root
        ):

            raise MediaStorageSecurityError(
                "Media path escapes storage root."
            )

        return output

    def store_illustration(
        self,
        illustration: NormalizedIllustration,
    ) -> StoredMedia:
        """
        Store a normalized illustration without
        overwriting any existing media file.
        """

        if not isinstance(
            illustration,
            NormalizedIllustration,
        ):

            raise MediaStorageError(
                "Normalized illustration required."
            )

        if (
            illustration.content_type
            != NORMALIZED_CONTENT_TYPE
        ):

            raise MediaStorageError(
                "Unsupported normalized content type."
            )

        if (
            illustration.width != TARGET_IMAGE_WIDTH
            or illustration.height != TARGET_IMAGE_HEIGHT
        ):

            raise MediaStorageError(
                "Invalid normalized illustration dimensions."
            )

        data = illustration.image_bytes

        if not isinstance(data, bytes):

            raise MediaStorageError(
                "Illustration data must be bytes."
            )

        if not data or len(data) > MAX_IMAGE_BYTES:

            raise MediaStorageError(
                "Invalid normalized illustration size."
            )

        digest = calculate_sha256(
            data
        )

        storage_key = build_media_key(

            MediaKind.ILLUSTRATION,

            digest,

            illustration.content_type,
        )

        temporary_path = None

        try:

            destination = self.resolve_storage_path(

                storage_key,

                create_directories=True,
            )

            # Write a temporary file beside the destination.

            with tempfile.NamedTemporaryFile(

                mode="wb",

                prefix=".upload-",

                suffix=".tmp",

                dir=destination.parent,

                delete=False,

            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                temporary_file.write(
                    data
                )

                temporary_file.flush()

                os.fsync(
                    temporary_file.fileno()
                )

            # Confirm the directory remains valid.

            self.validate_directory_chain(
                destination.parent
            )

            # Publish the complete file without overwrite.
            #
            # If an identical key already exists,
            # verify the existing file instead.

            try:

                os.link(

                    temporary_path,

                    destination,
                )

            except FileExistsError:

                pass

            # Verify the file actually available
            # under the final storage key.

            self.read_illustration(

                storage_key=storage_key,

                expected_sha256=digest,

                expected_size_bytes=len(data),
            )

            return StoredMedia(

                storage_backend="local",

                storage_key=storage_key,

                sha256_digest=digest,

                content_type=(
                    illustration.content_type
                ),

                size_bytes=len(data),
            )

        except MediaStorageError:

            raise

        except OSError:

            raise MediaStorageError(
                "Could not securely store illustration."
            ) from None

        finally:

            if temporary_path is not None:

                try:

                    temporary_path.unlink(
                        missing_ok=True
                    )

                except OSError:

                    raise MediaStorageError(
                        "Could not clean up temporary "
                        "media file."
                    ) from None

    def read_illustration(
        self,
        storage_key: str,
        expected_sha256: str,
        expected_size_bytes: int,
    ) -> bytes:
        """
        Read and verify an illustration against
        its trusted database metadata.
        """

        if (
            type(expected_size_bytes) is not int
            or expected_size_bytes <= 0
            or expected_size_bytes > MAX_IMAGE_BYTES
        ):

            raise MediaIntegrityError(
                "Invalid expected media size."
            )

        try:

            validate_sha256(
                expected_sha256
            )

            expected_key = build_media_key(

                MediaKind.ILLUSTRATION,

                expected_sha256,

                NORMALIZED_CONTENT_TYPE,
            )

        except MediaKeyError:

            raise MediaIntegrityError(
                "Invalid expected SHA-256 digest."
            ) from None

        if storage_key != expected_key:

            raise MediaIntegrityError(
                "Storage key does not match "
                "expected media digest."
            )

        try:

            path = self.resolve_storage_path(
                storage_key
            )

            information = path.lstat()

            if self.is_unsafe_link(
                information
            ):

                raise MediaStorageSecurityError(
                    "Linked media files are not permitted."
                )

            if not stat.S_ISREG(
                information.st_mode
            ):

                raise MediaStorageSecurityError(
                    "Media path is not a regular file."
                )

            flags = (

                os.O_RDONLY

                | getattr(os, "O_BINARY", 0)

                | getattr(os, "O_NOFOLLOW", 0)

                | getattr(os, "O_NONBLOCK", 0)
            )

            descriptor = os.open(
                path,
                flags,
            )

            with os.fdopen(

                descriptor,

                "rb",

            ) as media_file:

                opened_information = os.fstat(
                    media_file.fileno()
                )

                if not stat.S_ISREG(
                    opened_information.st_mode
                ):

                    raise MediaStorageSecurityError(
                        "Opened media is not a regular file."
                    )

                if (

                    information.st_dev,

                    information.st_ino,

                ) != (

                    opened_information.st_dev,

                    opened_information.st_ino,
                ):

                    raise MediaStorageSecurityError(
                        "Media file changed during access."
                    )

                if (
                    opened_information.st_size
                    != expected_size_bytes
                ):

                    raise MediaIntegrityError(
                        "Stored media size does not match."
                    )

                data = media_file.read(
                    MAX_IMAGE_BYTES + 1
                )

            if len(data) != expected_size_bytes:

                raise MediaIntegrityError(
                    "Stored media byte count does not match."
                )

            if calculate_sha256(data) != expected_sha256:

                raise MediaIntegrityError(
                    "Stored media SHA-256 integrity "
                    "verification failed."
                )

            return data

        except FileNotFoundError:

            raise MediaNotFoundError(
                "Stored illustration was not found."
            ) from None

        except MediaStorageError:

            raise

        except OSError:

            raise MediaStorageError(
                "Could not read stored illustration."
            ) from None


def get_media_storage() -> LocalMediaStorage:
    """Create the configured private media storage service."""

    return LocalMediaStorage()