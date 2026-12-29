import unittest
import uuid
import hashlib

from datetime import datetime, timedelta, timezone

from app.services.storybook_integrity import (
    StorybookIntegrityError,
    FINGERPRINT_SCHEMA_VERSION,
    serialize_uuid,
    serialize_datetime,
    canonical_json,
    calculate_content_fingerprint,
)


class TestStorybookIntegrity(unittest.TestCase):

    def setUp(self):

        self.payload = {
            "fingerprint_schema_version": (
                FINGERPRINT_SCHEMA_VERSION
            ),
            "title": "Exploring Rajasthan",
            "language_code": "en",
            "age_band": "4-6",
            "pages": [
                {
                    "page_number": 1,
                    "page_text": (
                        "Jaipur is the capital "
                        "of Rajasthan."
                    ),
                },
                {
                    "page_number": 2,
                    "page_text": (
                        "Let us explore the "
                        "Thar Desert."
                    ),
                },
            ],
        }

    def test_fingerprint_is_sha256(self):

        fingerprint = calculate_content_fingerprint(
            self.payload
        )

        self.assertEqual(
            len(fingerprint),
            64,
        )

        self.assertTrue(
            all(
                character in "0123456789abcdef"
                for character in fingerprint
            )
        )

    def test_matches_standard_sha256(self):

        serialized = canonical_json(
            self.payload
        )

        expected = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        self.assertEqual(
            calculate_content_fingerprint(
                self.payload
            ),
            expected,
        )

    def test_identical_content_identical_fingerprint(self):

        first = calculate_content_fingerprint(
            self.payload
        )

        second = calculate_content_fingerprint(
            self.payload
        )

        self.assertEqual(
            first,
            second,
        )

    def test_dictionary_order_does_not_change_fingerprint(
        self,
    ):

        first = {
            "title": "Rajasthan",
            "language": "en",
        }

        second = {
            "language": "en",
            "title": "Rajasthan",
        }

        self.assertEqual(
            calculate_content_fingerprint(first),
            calculate_content_fingerprint(second),
        )

    def test_nested_dictionary_order(self):

        first = {
            "activity": {
                "question": "What is the capital?",
                "answer": "Jaipur",
            }
        }

        second = {
            "activity": {
                "answer": "Jaipur",
                "question": "What is the capital?",
            }
        }

        self.assertEqual(
            calculate_content_fingerprint(first),
            calculate_content_fingerprint(second),
        )

    def test_page_order_changes_fingerprint(self):

        original = calculate_content_fingerprint(
            self.payload
        )

        self.payload["pages"].reverse()

        modified = calculate_content_fingerprint(
            self.payload
        )

        self.assertNotEqual(
            original,
            modified,
        )

    def test_page_text_change_detected(self):

        original = calculate_content_fingerprint(
            self.payload
        )

        self.payload["pages"][0]["page_text"] = (
            "Modified educational content."
        )

        modified = calculate_content_fingerprint(
            self.payload
        )

        self.assertNotEqual(
            original,
            modified,
        )

    def test_title_change_detected(self):

        original = calculate_content_fingerprint(
            self.payload
        )

        self.payload["title"] = (
            "A Different Adventure"
        )

        self.assertNotEqual(
            original,
            calculate_content_fingerprint(
                self.payload
            ),
        )

    def test_language_change_detected(self):

        original = calculate_content_fingerprint(
            self.payload
        )

        self.payload["language_code"] = "hi"

        self.assertNotEqual(
            original,
            calculate_content_fingerprint(
                self.payload
            ),
        )

    def test_age_band_change_detected(self):

        original = calculate_content_fingerprint(
            self.payload
        )

        self.payload["age_band"] = "7-8"

        self.assertNotEqual(
            original,
            calculate_content_fingerprint(
                self.payload
            ),
        )

    def test_activity_answer_change_detected(self):

        first = {
            "question": "What is Rajasthan's capital?",
            "options": [
                "Jaipur",
                "Jodhpur",
                "Udaipur",
            ],
            "correct_option_index": 0,
        }

        second = {
            **first,
            "correct_option_index": 1,
        }

        self.assertNotEqual(
            calculate_content_fingerprint(first),
            calculate_content_fingerprint(second),
        )

    def test_activity_option_order_detected(self):

        first = {
            "options": [
                "Jaipur",
                "Jodhpur",
            ]
        }

        second = {
            "options": [
                "Jodhpur",
                "Jaipur",
            ]
        }

        self.assertNotEqual(
            calculate_content_fingerprint(first),
            calculate_content_fingerprint(second),
        )

    def test_unicode_content_supported(self):

        payload = {
            "title": "भारत की यात्रा",
            "description": "বাংলার গল্প",
        }

        serialized = canonical_json(payload)

        self.assertIn(
            "भारत की यात्रा",
            serialized,
        )

        self.assertEqual(
            len(
                calculate_content_fingerprint(
                    payload
                )
            ),
            64,
        )

    def test_null_and_empty_string_are_different(self):

        self.assertNotEqual(
            calculate_content_fingerprint({
                "narration_url": None
            }),
            calculate_content_fingerprint({
                "narration_url": ""
            }),
        )

    def test_invalid_json_value_rejected(self):

        with self.assertRaises(
            StorybookIntegrityError
        ):

            canonical_json({
                "invalid": object()
            })

    def test_nan_value_rejected(self):

        with self.assertRaises(
            StorybookIntegrityError
        ):

            canonical_json({
                "invalid": float("nan")
            })

    def test_infinite_value_rejected(self):

        with self.assertRaises(
            StorybookIntegrityError
        ):

            canonical_json({
                "invalid": float("inf")
            })

    def test_uuid_serialization(self):

        value = uuid.uuid4()

        self.assertEqual(
            serialize_uuid(value),
            str(value),
        )

    def test_null_uuid_serialization(self):

        self.assertIsNone(
            serialize_uuid(None)
        )

    def test_datetime_normalized_to_utc(self):

        ist = timezone(
            timedelta(hours=5, minutes=30)
        )

        local_time = datetime(
            2026, 12, 29,
            15, 30,
            tzinfo=ist,
        )

        utc_time = datetime(
            2026, 12, 29,
            10, 0,
            tzinfo=timezone.utc,
        )

        self.assertEqual(
            serialize_datetime(local_time),
            serialize_datetime(utc_time),
        )

    def test_naive_datetime_rejected(self):

        with self.assertRaises(
            StorybookIntegrityError
        ):

            serialize_datetime(
                datetime(2026, 12, 29)
            )

    def test_invalid_datetime_type_rejected(self):

        with self.assertRaises(
            StorybookIntegrityError
        ):

            serialize_datetime(
                "2026-12-29"
            )

    def test_null_datetime_supported(self):

        self.assertIsNone(
            serialize_datetime(None)
        )

    def test_schema_version_change_detected(self):

        first = {
            "fingerprint_schema_version": 1,
            "title": "Explore India",
        }

        second = {
            "fingerprint_schema_version": 2,
            "title": "Explore India",
        }

        self.assertNotEqual(
            calculate_content_fingerprint(first),
            calculate_content_fingerprint(second),
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)