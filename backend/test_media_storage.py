import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor

from dataclasses import replace

from io import BytesIO

from pathlib import Path

from PIL import Image

from app.services.media.config import (
    MediaSettings,
)

from app.services.media.keys import (
    calculate_sha256,
)

from app.services.media.storage import (
    LocalMediaStorage,
    StoredMedia,
    MediaStorageError,
    MediaIntegrityError,
    MediaNotFoundError,
    MediaStorageSecurityError,
)

from app.services.illustration_validation import (
    normalize_illustration,
)


class TestMediaStorage(unittest.TestCase):

    def setUp(self):

        self.temporary_directory = (
            tempfile.TemporaryDirectory()
        )

        self.addCleanup(
            self.temporary_directory.cleanup
        )

        self.root = (
            Path(self.temporary_directory.name)
            / "media"
        )

        self.root.mkdir()

        self.settings = MediaSettings(

            MEDIA_STORAGE_BACKEND="local",

            MEDIA_ROOT=self.root,

            _env_file=None,
        )

        self.storage = LocalMediaStorage(
            self.settings
        )

        self.illustration = self.create_illustration(
            "red"
        )

    def create_illustration(
        self,
        color,
    ):

        with BytesIO() as buffer:

            with Image.new(

                "RGB",

                (1024, 768),

                color,

            ) as image:

                image.save(
                    buffer,
                    format="PNG",
                )

            data = buffer.getvalue()

        return normalize_illustration(

            data,

            "image/png",
        )

    def physical_path(
        self,
        storage_key,
    ):

        return self.root.joinpath(
            *storage_key.split("/")
        )

    def read_stored(
        self,
        stored,
    ):

        return self.storage.read_illustration(

            storage_key=stored.storage_key,

            expected_sha256=stored.sha256_digest,

            expected_size_bytes=stored.size_bytes,
        )

    def test_valid_image_storage(self):

        result = self.storage.store_illustration(
            self.illustration
        )

        self.assertIsInstance(
            result,
            StoredMedia,
        )

        self.assertTrue(
            self.physical_path(
                result.storage_key
            ).is_file()
        )

        self.assertEqual(
            result.content_type,
            "image/png",
        )

    def test_storage_hash_matches_image(self):

        result = self.storage.store_illustration(
            self.illustration
        )

        self.assertEqual(

            result.sha256_digest,

            calculate_sha256(
                self.illustration.image_bytes
            ),
        )

    def test_read_stored_image(self):

        result = self.storage.store_illustration(
            self.illustration
        )

        self.assertEqual(

            self.read_stored(result),

            self.illustration.image_bytes,
        )

    def test_identical_image_deduplication(self):

        first = self.storage.store_illustration(
            self.illustration
        )

        second = self.storage.store_illustration(
            self.illustration
        )

        self.assertEqual(
            first.storage_key,
            second.storage_key,
        )

        files = list(
            self.root.rglob("*.png")
        )

        self.assertEqual(
            len(files),
            1,
        )

    def test_different_images_get_different_keys(self):

        first = self.storage.store_illustration(
            self.illustration
        )

        second = self.storage.store_illustration(
            self.create_illustration("blue")
        )

        self.assertNotEqual(
            first.storage_key,
            second.storage_key,
        )

    def test_corrupted_file_detected(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        path = self.physical_path(
            stored.storage_key
        )

        data = bytearray(
            path.read_bytes()
        )

        data[len(data) // 2] ^= 1

        path.write_bytes(
            bytes(data)
        )

        with self.assertRaises(
            MediaIntegrityError
        ):

            self.read_stored(
                stored
            )

    def test_corrupted_file_not_overwritten(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        path = self.physical_path(
            stored.storage_key
        )

        path.write_bytes(
            b"corrupted-data"
        )

        with self.assertRaises(
            MediaIntegrityError
        ):

            self.storage.store_illustration(
                self.illustration
            )

        self.assertEqual(

            path.read_bytes(),

            b"corrupted-data",
        )

    def test_missing_file_detected(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        self.physical_path(
            stored.storage_key
        ).unlink()

        with self.assertRaises(
            MediaNotFoundError
        ):

            self.read_stored(
                stored
            )

    def test_wrong_expected_hash_blocked(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        with self.assertRaises(
            MediaIntegrityError
        ):

            self.storage.read_illustration(

                storage_key=stored.storage_key,

                expected_sha256="a" * 64,

                expected_size_bytes=stored.size_bytes,
            )

    def test_wrong_expected_size_blocked(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        with self.assertRaises(
            MediaIntegrityError
        ):

            self.storage.read_illustration(

                storage_key=stored.storage_key,

                expected_sha256=stored.sha256_digest,

                expected_size_bytes=(
                    stored.size_bytes + 1
                ),
            )

    def test_path_traversal_blocked(self):

        with self.assertRaises(
            MediaStorageSecurityError
        ):

            self.storage.resolve_storage_path(
                "../private/file.png"
            )

    def test_absolute_path_blocked(self):

        with self.assertRaises(
            MediaStorageSecurityError
        ):

            self.storage.resolve_storage_path(
                "C:\\Windows\\file.png"
            )

    def test_invalid_normalized_dimensions(self):

        invalid = replace(

            self.illustration,

            width=10,
        )

        with self.assertRaises(
            MediaStorageError
        ):

            self.storage.store_illustration(
                invalid
            )

    def test_non_normalized_object_blocked(self):

        with self.assertRaises(
            MediaStorageError
        ):

            self.storage.store_illustration(
                b"invalid-image"
            )

    def test_temporary_files_cleaned_up(self):

        self.storage.store_illustration(
            self.illustration
        )

        temporary_files = list(
            self.root.rglob(".upload-*.tmp")
        )

        self.assertEqual(
            temporary_files,
            [],
        )

    def test_symbolic_link_file_blocked(self):

        stored = self.storage.store_illustration(
            self.illustration
        )

        original = self.physical_path(
            stored.storage_key
        )

        target = (

            Path(
                self.temporary_directory.name
            )

            / "external.png"
        )

        original.rename(
            target
        )

        try:

            original.symlink_to(
                target
            )

        except OSError:

            self.skipTest(
                "Symbolic link creation unavailable "
                "for this Windows account."
            )

        with self.assertRaises(
            MediaStorageSecurityError
        ):

            self.read_stored(
                stored
            )

    def test_concurrent_duplicate_storage(self):

        with ThreadPoolExecutor(
            max_workers=4
        ) as executor:

            results = list(

                executor.map(

                    self.storage.store_illustration,

                    [self.illustration] * 8,
                )
            )

        keys = {

            result.storage_key

            for result in results
        }

        self.assertEqual(
            len(keys),
            1,
        )

        self.assertEqual(

            len(list(
                self.root.rglob("*.png")
            )),

            1,
        )

        self.assertEqual(

            list(
                self.root.rglob(".upload-*.tmp")
            ),

            [],
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)