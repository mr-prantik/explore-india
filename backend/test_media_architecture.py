import hashlib
import tempfile
import unittest

from pathlib import Path

from pydantic import ValidationError

from app.services.media.config import (
    BACKEND_DIR,
    MediaConfigurationError,
    MediaSettings,
    resolve_media_root,
)

from app.services.media.keys import (
    MediaKeyError,
    MediaKind,
    build_media_key,
    calculate_sha256,
    validate_media_key,
    validate_sha256,
)


class TestMediaConfiguration(unittest.TestCase):

    def test_local_storage_backend(self):

        settings = MediaSettings(
            MEDIA_STORAGE_BACKEND="local",
            MEDIA_ROOT="var/media-test",
            _env_file=None,
        )

        self.assertEqual(
            settings.MEDIA_STORAGE_BACKEND,
            "local",
        )

    def test_relative_media_root(self):

        settings = MediaSettings(
            MEDIA_ROOT="var/media-test",
            _env_file=None,
        )

        expected = (
            BACKEND_DIR / "var/media-test"
        ).resolve()

        self.assertEqual(
            resolve_media_root(settings),
            expected,
        )

    def test_absolute_media_root(self):

        with tempfile.TemporaryDirectory() as directory:

            settings = MediaSettings(
                MEDIA_ROOT=Path(directory) / "media",
                _env_file=None,
            )

            root = resolve_media_root(settings)

            self.assertTrue(root.is_absolute())

            self.assertFalse(root.exists())

    def test_invalid_storage_backend(self):

        with self.assertRaises(ValidationError):

            MediaSettings(
                MEDIA_STORAGE_BACKEND="unknown",
                _env_file=None,
            )

    def test_empty_media_root(self):

        with self.assertRaises(ValidationError):

            MediaSettings(
                MEDIA_ROOT="   ",
                _env_file=None,
            )

    def test_backend_root_blocked(self):

        settings = MediaSettings(
            MEDIA_ROOT=BACKEND_DIR,
            _env_file=None,
        )

        with self.assertRaises(MediaConfigurationError):

            resolve_media_root(settings)

    def test_protected_directories_blocked(self):

        protected_paths = [
            BACKEND_DIR / "app",
            BACKEND_DIR / "app/media",
            BACKEND_DIR / "migrations",
            BACKEND_DIR / "venv",
            BACKEND_DIR / "static",
            BACKEND_DIR / "public",
            BACKEND_DIR.parent / "src",
            BACKEND_DIR.parent / "assets",
            BACKEND_DIR.parent / ".git",
        ]

        for path in protected_paths:

            with self.subTest(path=path):

                settings = MediaSettings(
                    MEDIA_ROOT=path,
                    _env_file=None,
                )

                with self.assertRaises(
                    MediaConfigurationError
                ):

                    resolve_media_root(settings)

    def test_parent_directory_blocked(self):

        settings = MediaSettings(
            MEDIA_ROOT=BACKEND_DIR.parent,
            _env_file=None,
        )

        with self.assertRaises(
            MediaConfigurationError
        ):

            resolve_media_root(settings)

    def test_path_traversal_to_protected_directory(self):

        settings = MediaSettings(
            MEDIA_ROOT="var/../app/media",
            _env_file=None,
        )

        with self.assertRaises(
            MediaConfigurationError
        ):

            resolve_media_root(settings)

    def test_existing_file_as_root_blocked(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "file.txt"

            path.write_text(
                "test",
                encoding="utf-8",
            )

            settings = MediaSettings(
                MEDIA_ROOT=path,
                _env_file=None,
            )

            with self.assertRaises(
                MediaConfigurationError
            ):

                resolve_media_root(settings)


class TestMediaKeys(unittest.TestCase):

    def setUp(self):

        self.data = b"simulated-media-content"

        self.digest = hashlib.sha256(
            self.data
        ).hexdigest()

    def test_sha256_calculation(self):

        self.assertEqual(
            calculate_sha256(self.data),
            self.digest,
        )

    def test_identical_content_same_hash(self):

        self.assertEqual(
            calculate_sha256(self.data),
            calculate_sha256(self.data),
        )

    def test_modified_content_different_hash(self):

        self.assertNotEqual(
            calculate_sha256(self.data),
            calculate_sha256(self.data + b"changed"),
        )

    def test_empty_media_blocked(self):

        with self.assertRaises(MediaKeyError):

            calculate_sha256(b"")

    def test_non_bytes_blocked(self):

        with self.assertRaises(MediaKeyError):

            calculate_sha256("invalid")

    def test_valid_sha256(self):

        self.assertEqual(
            validate_sha256(self.digest),
            self.digest,
        )

    def test_invalid_sha256(self):

        invalid_values = [
            "",
            "abc",
            "g" * 64,
            "A" * 64,
            "a" * 65,
            "a" * 63,
            "a" * 64 + "\n",
            None,
        ]

        for value in invalid_values:

            with self.subTest(value=value):

                with self.assertRaises(MediaKeyError):

                    validate_sha256(value)

    def test_png_key(self):

        key = build_media_key(
            MediaKind.ILLUSTRATION,
            self.digest,
            "image/png",
        )

        self.assertEqual(
            key,
            (
                "illustrations/sha256/"
                f"{self.digest[:2]}/"
                f"{self.digest}.png"
            ),
        )

    def test_jpeg_key(self):

        key = build_media_key(
            MediaKind.ILLUSTRATION,
            self.digest,
            "image/jpeg",
        )

        self.assertTrue(
            key.endswith(".jpg")
        )

    def test_webp_key(self):

        key = build_media_key(
            MediaKind.ILLUSTRATION,
            self.digest,
            "image/webp",
        )

        self.assertTrue(
            key.endswith(".webp")
        )

    def test_narration_key(self):

        key = build_media_key(
            MediaKind.NARRATION,
            self.digest,
            "audio/mpeg",
        )

        self.assertTrue(
            key.startswith("narrations/sha256/")
        )

        self.assertTrue(
            key.endswith(".mp3")
        )

    def test_unsupported_image_format(self):

        with self.assertRaises(MediaKeyError):

            build_media_key(
                MediaKind.ILLUSTRATION,
                self.digest,
                "image/svg+xml",
            )

    def test_wrong_media_kind(self):

        with self.assertRaises(MediaKeyError):

            build_media_key(
                "documents",
                self.digest,
                "image/png",
            )

    def test_media_type_mismatch(self):

        with self.assertRaises(MediaKeyError):

            build_media_key(
                MediaKind.ILLUSTRATION,
                self.digest,
                "audio/mpeg",
            )

    def test_valid_media_key(self):

        key = build_media_key(
            MediaKind.ILLUSTRATION,
            self.digest,
            "image/png",
        )

        self.assertEqual(
            validate_media_key(key),
            key,
        )

    def test_path_traversal_blocked(self):

        invalid_keys = [
            "../secret.txt",
            "../" + self.digest + ".png",
            "illustrations/../private/file.png",
            (
                "illustrations/sha256/../"
                f"{self.digest}.png"
            ),
        ]

        for key in invalid_keys:

            with self.subTest(key=key):

                with self.assertRaises(MediaKeyError):

                    validate_media_key(key)

    def test_absolute_path_blocked(self):

        invalid_keys = [
            "/var/media/file.png",
            "C:\\Windows\\file.png",
            "\\\\server\\share\\file.png",
        ]

        for key in invalid_keys:

            with self.subTest(key=key):

                with self.assertRaises(MediaKeyError):

                    validate_media_key(key)

    def test_invalid_prefix(self):

        prefix = (
            "ff"
            if self.digest[:2] != "ff"
            else "00"
        )

        key = (
            f"illustrations/sha256/{prefix}/"
            f"{self.digest}.png"
        )

        with self.assertRaises(MediaKeyError):

            validate_media_key(key)

    def test_unsupported_extension(self):

        key = (
            f"illustrations/sha256/{self.digest[:2]}/"
            f"{self.digest}.exe"
        )

        with self.assertRaises(MediaKeyError):

            validate_media_key(key)

    def test_external_url_blocked(self):

        with self.assertRaises(MediaKeyError):

            validate_media_key(
                "https://example.com/image.png"
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)