import json
import unittest
import uuid

from copy import deepcopy

from pydantic import ValidationError

from app.schemas.ai_storybook import (
    StorybookPageCandidate,
    StorybookActivityCandidate,
    StorybookGenerationResponse,
)


class TestAIStorybookSchema(unittest.TestCase):

    def setUp(self):

        self.fact_id = str(uuid.uuid4())

        self.second_fact_id = str(uuid.uuid4())

        self.page = {
            "page_number": 1,

            "page_text": (
                "Our magical train has reached Jaipur."
            ),

            "illustration_prompt": (
                "A cheerful magical train in Jaipur."
            ),

            "alt_text": (
                "A colourful train beside pink buildings."
            ),

            "fact_ids": [
                self.fact_id,
            ],
        }

        self.activity = {
            "sequence": 1,

            "page_number": 1,

            "activity_type": "multiple_choice",

            "question": (
                "What is the capital of Rajasthan?"
            ),

            "options": [
                "Jaipur",
                "Mumbai",
                "Kolkata",
            ],

            "correct_option_index": 0,

            "explanation": (
                "Jaipur is the capital of Rajasthan."
            ),

            "fact_ids": [
                self.fact_id,
            ],
        }

        self.storybook = {
            "title": "Our Magical Rajasthan Journey",

            "description": (
                "A simulated educational adventure."
            ),

            "pages": [
                deepcopy(self.page),
            ],

            "activities": [
                deepcopy(self.activity),
            ],
        }

    def validate_book(self, payload=None):

        return StorybookGenerationResponse.model_validate(
            self.storybook
            if payload is None
            else payload
        )

    # ------------------------------------
    # Valid responses
    # ------------------------------------

    def test_valid_story_page(self):

        page = StorybookPageCandidate.model_validate(
            self.page
        )

        self.assertEqual(page.page_number, 1)

        self.assertEqual(
            page.fact_ids[0],
            uuid.UUID(self.fact_id),
        )

    def test_valid_multiple_choice_activity(self):

        activity = (
            StorybookActivityCandidate.model_validate(
                self.activity
            )
        )

        self.assertEqual(
            activity.activity_type,
            "multiple_choice",
        )

        self.assertEqual(
            activity.correct_option_index,
            0,
        )

    def test_valid_true_false_activity(self):

        self.activity["activity_type"] = "true_false"

        self.activity["options"] = [
            "True",
            "False",
        ]

        self.activity["question"] = (
            "Jaipur is the capital of Rajasthan."
        )

        activity = (
            StorybookActivityCandidate.model_validate(
                self.activity
            )
        )

        self.assertEqual(
            activity.activity_type,
            "true_false",
        )

    def test_valid_storybook_response(self):

        storybook = self.validate_book()

        self.assertEqual(
            len(storybook.pages),
            1,
        )

        self.assertEqual(
            len(storybook.activities),
            1,
        )

    def test_valid_end_of_story_activity(self):

        self.storybook["activities"][0][
            "page_number"
        ] = None

        storybook = self.validate_book()

        self.assertIsNone(
            storybook.activities[0].page_number
        )

    def test_valid_json_response(self):

        serialized = json.dumps(
            self.storybook
        )

        result = (
            StorybookGenerationResponse.model_validate_json(
                serialized
            )
        )

        self.assertEqual(
            result.title,
            self.storybook["title"],
        )

    def test_json_round_trip(self):

        original = self.validate_book()

        serialized = original.model_dump_json()

        restored = (
            StorybookGenerationResponse.model_validate_json(
                serialized
            )
        )

        self.assertEqual(original, restored)

    # ------------------------------------
    # Required and unauthorized fields
    # ------------------------------------

    def test_missing_title(self):

        del self.storybook["title"]

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_missing_description(self):

        del self.storybook["description"]

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_missing_page_fields(self):

        for field in (
            "page_number",
            "page_text",
            "illustration_prompt",
            "alt_text",
            "fact_ids",
        ):

            with self.subTest(field=field):

                payload = deepcopy(self.page)

                del payload[field]

                with self.assertRaises(ValidationError):

                    StorybookPageCandidate.model_validate(
                        payload
                    )

    def test_missing_activity_fields(self):

        for field in (
            "sequence",
            "page_number",
            "activity_type",
            "question",
            "options",
            "correct_option_index",
            "explanation",
            "fact_ids",
        ):

            with self.subTest(field=field):

                payload = deepcopy(self.activity)

                del payload[field]

                with self.assertRaises(ValidationError):

                    StorybookActivityCandidate.model_validate(
                        payload
                    )

    def test_backend_controlled_fields_blocked(self):

        unauthorized_fields = {
            "id": str(uuid.uuid4()),
            "storybook_id": str(uuid.uuid4()),
            "destination_id": str(uuid.uuid4()),
            "category_id": str(uuid.uuid4()),
            "status": "published",
            "review_status": "approved",
            "reviewed_by": str(uuid.uuid4()),
            "published_by": str(uuid.uuid4()),
        }

        for field, value in unauthorized_fields.items():

            with self.subTest(field=field):

                payload = deepcopy(self.storybook)

                payload[field] = value

                with self.assertRaises(ValidationError):

                    self.validate_book(payload)

    def test_unexpected_page_fields_blocked(self):

        self.page["illustration_url"] = (
            "https://example.com/image.png"
        )

        with self.assertRaises(ValidationError):

            StorybookPageCandidate.model_validate(
                self.page
            )

    def test_unexpected_activity_fields_blocked(self):

        self.activity["page_id"] = str(
            uuid.uuid4()
        )

        with self.assertRaises(ValidationError):

            StorybookActivityCandidate.model_validate(
                self.activity
            )

    # ------------------------------------
    # Text validation
    # ------------------------------------

    def test_blank_title_rejected(self):

        self.storybook["title"] = "   "

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_oversized_title_rejected(self):

        self.storybook["title"] = "x" * 201

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_invalid_page_text(self):

        for value in (
            "",
            "   ",
            None,
            123,
            "x" * 2001,
        ):

            with self.subTest(value_type=type(value).__name__):

                payload = deepcopy(self.page)

                payload["page_text"] = value

                with self.assertRaises(ValidationError):

                    StorybookPageCandidate.model_validate(
                        payload
                    )

    def test_text_normalization(self):

        self.storybook["title"] = (
            "  Our Magical Journey  "
        )

        result = self.validate_book()

        self.assertEqual(
            result.title,
            "Our Magical Journey",
        )

    # ------------------------------------
    # Fact reference validation
    # ------------------------------------

    def test_invalid_fact_identifier(self):

        self.page["fact_ids"] = [
            "fabricated-invalid-id",
        ]

        with self.assertRaises(ValidationError):

            StorybookPageCandidate.model_validate(
                self.page
            )

    def test_duplicate_page_fact_ids(self):

        self.page["fact_ids"] = [
            self.fact_id,
            self.fact_id,
        ]

        with self.assertRaises(ValidationError):

            StorybookPageCandidate.model_validate(
                self.page
            )

    def test_duplicate_activity_fact_ids(self):

        self.activity["fact_ids"] = [
            self.fact_id,
            self.fact_id,
        ]

        with self.assertRaises(ValidationError):

            StorybookActivityCandidate.model_validate(
                self.activity
            )

    def test_empty_fact_references(self):

        for model, data in (
            (
                StorybookPageCandidate,
                self.page,
            ),
            (
                StorybookActivityCandidate,
                self.activity,
            ),
        ):

            with self.subTest(model=model.__name__):

                payload = deepcopy(data)

                payload["fact_ids"] = []

                with self.assertRaises(ValidationError):

                    model.model_validate(payload)

    def test_excessive_fact_references(self):

        self.page["fact_ids"] = [
            str(uuid.uuid4())
            for _ in range(5)
        ]

        with self.assertRaises(ValidationError):

            StorybookPageCandidate.model_validate(
                self.page
            )

    def test_multiple_distinct_fact_references(self):

        self.page["fact_ids"] = [
            self.fact_id,
            self.second_fact_id,
        ]

        page = StorybookPageCandidate.model_validate(
            self.page
        )

        self.assertEqual(
            len(page.fact_ids),
            2,
        )

    # ------------------------------------
    # Page structure validation
    # ------------------------------------

    def test_empty_pages_rejected(self):

        self.storybook["pages"] = []

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_excessive_pages_rejected(self):

        self.storybook["pages"] = [
            deepcopy(self.page)
            for _ in range(11)
        ]

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_invalid_page_number(self):

        for value in (0, -1, 11, "1", True):

            with self.subTest(value=value):

                payload = deepcopy(self.page)

                payload["page_number"] = value

                with self.assertRaises(ValidationError):

                    StorybookPageCandidate.model_validate(
                        payload
                    )

    def test_nonconsecutive_page_numbers(self):

        second_page = deepcopy(
            self.page
        )

        second_page["page_number"] = 3

        self.storybook["pages"].append(
            second_page
        )

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_duplicate_page_numbers(self):

        self.storybook["pages"].append(
            deepcopy(self.page)
        )

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_valid_consecutive_pages(self):

        second_page = deepcopy(self.page)

        second_page["page_number"] = 2

        self.storybook["pages"].append(
            second_page
        )

        result = self.validate_book()

        self.assertEqual(
            [page.page_number for page in result.pages],
            [1, 2],
        )

    # ------------------------------------
    # Activity structure validation
    # ------------------------------------

    def test_empty_activities_rejected(self):

        self.storybook["activities"] = []

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_excessive_activities_rejected(self):

        self.storybook["activities"] = [
            deepcopy(self.activity)
            for _ in range(5)
        ]

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_invalid_activity_type(self):

        self.activity["activity_type"] = "unknown_game"

        with self.assertRaises(ValidationError):

            StorybookActivityCandidate.model_validate(
                self.activity
            )

    def test_invalid_correct_answer_index(self):

        for value in (-1, 3, 10, "0", True):

            with self.subTest(value=value):

                payload = deepcopy(self.activity)

                payload["correct_option_index"] = value

                with self.assertRaises(ValidationError):

                    StorybookActivityCandidate.model_validate(
                        payload
                    )

    def test_invalid_option_counts(self):

        for options in (
            [],
            ["Jaipur"],
            ["A", "B", "C", "D", "E"],
        ):

            with self.subTest(options=options):

                payload = deepcopy(self.activity)

                payload["options"] = options

                with self.assertRaises(ValidationError):

                    StorybookActivityCandidate.model_validate(
                        payload
                    )

    def test_duplicate_options_rejected(self):

        self.activity["options"] = [
            "Jaipur",
            "  JAIPUR  ",
            "Mumbai",
        ]

        with self.assertRaises(ValidationError):

            StorybookActivityCandidate.model_validate(
                self.activity
            )

    def test_invalid_true_false_options(self):

        self.activity["activity_type"] = "true_false"

        self.activity["options"] = [
            "Yes",
            "No",
        ]

        with self.assertRaises(ValidationError):

            StorybookActivityCandidate.model_validate(
                self.activity
            )

    def test_nonexistent_activity_page(self):

        self.storybook["activities"][0][
            "page_number"
        ] = 2

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_invalid_activity_sequence(self):

        self.storybook["activities"][0][
            "sequence"
        ] = 2

        with self.assertRaises(ValidationError):

            self.validate_book()

    def test_duplicate_activity_sequence(self):

        self.storybook["activities"].append(
            deepcopy(self.activity)
        )

        with self.assertRaises(ValidationError):

            self.validate_book()

    # ------------------------------------
    # Malformed AI responses
    # ------------------------------------

    def test_malformed_json_rejected(self):

        with self.assertRaises(ValidationError):

            StorybookGenerationResponse.model_validate_json(
                '{"title":'
            )

    def test_non_object_json_rejected(self):

        for payload in (
            "null",
            "[]",
            '"storybook"',
            "123",
        ):

            with self.subTest(payload=payload):

                with self.assertRaises(ValidationError):

                    StorybookGenerationResponse.model_validate_json(
                        payload
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)