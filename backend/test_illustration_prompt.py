import unittest
import uuid

from pydantic import ValidationError

from app.services.illustration_prompt import (
    IllustrationSupportingFact,
    IllustrationPageContext,
    IllustrationPromptError,
    build_illustration_prompt,
)


class TestIllustrationPrompt(unittest.TestCase):

    def setUp(self):

        self.source_id = uuid.uuid4()

        self.fact_one = IllustrationSupportingFact(

            fact_id=uuid.uuid4(),

            knowledge_source_id=self.source_id,

            fact_fingerprint="a" * 64,

            fact_text=(
                "Rajasthan is a state in "
                "northwestern India."
            ),
        )

        self.fact_two = IllustrationSupportingFact(

            fact_id=uuid.uuid4(),

            knowledge_source_id=self.source_id,

            fact_fingerprint="b" * 64,

            fact_text=(
                "The Thar Desert covers a large "
                "part of western Rajasthan."
            ),
        )

        self.context_data = {

            "storybook_id": uuid.uuid4(),

            "story_version_id": uuid.uuid4(),

            "story_page_id": uuid.uuid4(),

            "destination_id": uuid.uuid4(),

            "category_id": uuid.uuid4(),

            "destination_name": "Rajasthan",

            "category_name": "Geography",

            "age_band": "4-6",

            "language_code": "en",

            "page_number": 1,

            "page_text": (
                "Our magical train visits "
                "the desert in Rajasthan."
            ),

            "illustration_prompt": (
                "A friendly magical train "
                "travelling through a sandy desert."
            ),

            "supporting_facts": (
                self.fact_one,
                self.fact_two,
            ),
        }

    def context(self, **overrides):

        data = {
            **self.context_data,
            **overrides,
        }

        return IllustrationPageContext(
            **data
        )

    def test_valid_prompt_generation(self):

        result = build_illustration_prompt(
            self.context()
        )

        self.assertTrue(
            result.prompt
        )

        self.assertEqual(
            result.story_page_id,
            self.context_data["story_page_id"],
        )

        self.assertEqual(
            len(result.page_context_fingerprint),
            64,
        )

    def test_destination_and_category_in_prompt(self):

        result = build_illustration_prompt(
            self.context()
        )

        self.assertIn(
            "Rajasthan",
            result.prompt,
        )

        self.assertIn(
            "Geography",
            result.prompt,
        )

    def test_supporting_facts_in_prompt(self):

        result = build_illustration_prompt(
            self.context()
        )

        for fact in (
            self.fact_one,
            self.fact_two,
        ):

            self.assertIn(
                fact.fact_text,
                result.prompt,
            )

    def test_safety_instructions_in_prompt(self):

        result = build_illustration_prompt(
            self.context()
        )

        self.assertIn(
            "untrusted reference data",
            result.prompt,
        )

        self.assertIn(
            "human educational and child-safety review",
            result.prompt,
        )

    def test_internal_identifiers_not_in_provider_prompt(self):

        result = build_illustration_prompt(
            self.context()
        )

        identifiers = [

            self.context_data["storybook_id"],

            self.context_data["story_version_id"],

            self.context_data["story_page_id"],

            self.fact_one.fact_id,

            self.source_id,
        ]

        for identifier in identifiers:

            self.assertNotIn(
                str(identifier),
                result.prompt,
            )

    def test_deterministic_fingerprint(self):

        first = build_illustration_prompt(
            self.context()
        )

        second = build_illustration_prompt(
            self.context()
        )

        self.assertEqual(
            first.prompt,
            second.prompt,
        )

        self.assertEqual(
            first.page_context_fingerprint,
            second.page_context_fingerprint,
        )

    def test_fact_order_does_not_change_fingerprint(self):

        first = build_illustration_prompt(
            self.context()
        )

        second = build_illustration_prompt(
            self.context(
                supporting_facts=(
                    self.fact_two,
                    self.fact_one,
                )
            )
        )

        self.assertEqual(
            first.page_context_fingerprint,
            second.page_context_fingerprint,
        )

    def test_content_changes_invalidate_fingerprint(self):

        original = build_illustration_prompt(
            self.context()
        )

        changes = {

            "page_text": "A different story page.",

            "illustration_prompt": "A different scene.",

            "destination_name": "Kerala",

            "category_name": "Nature & Wildlife",

            "age_band": "7-8",

            "language_code": "hi",

            "page_number": 2,

            "story_page_id": uuid.uuid4(),

            "story_version_id": uuid.uuid4(),

            "destination_id": uuid.uuid4(),
        }

        for field, value in changes.items():

            with self.subTest(field=field):

                modified = build_illustration_prompt(
                    self.context(
                        **{field: value}
                    )
                )

                self.assertNotEqual(
                    original.page_context_fingerprint,
                    modified.page_context_fingerprint,
                )

    def test_changed_fact_fingerprint(self):

        original = build_illustration_prompt(
            self.context()
        )

        modified_fact = (
            self.fact_one.model_dump()
        )

        modified_fact["fact_fingerprint"] = "c" * 64

        updated_fact = IllustrationSupportingFact(
            **modified_fact
        )

        modified = build_illustration_prompt(
            self.context(
                supporting_facts=(
                    updated_fact,
                    self.fact_two,
                )
            )
        )

        self.assertNotEqual(
            original.page_context_fingerprint,
            modified.page_context_fingerprint,
        )

    def test_changed_fact_text(self):

        original = build_illustration_prompt(
            self.context()
        )

        fact_data = self.fact_one.model_dump()

        fact_data["fact_text"] = (
            "Rajasthan is located in India."
        )

        modified = build_illustration_prompt(
            self.context(
                supporting_facts=(
                    IllustrationSupportingFact(
                        **fact_data
                    ),
                    self.fact_two,
                )
            )
        )

        self.assertNotEqual(
            original.page_context_fingerprint,
            modified.page_context_fingerprint,
        )

    def test_empty_supporting_facts_blocked(self):

        with self.assertRaises(ValidationError):

            self.context(
                supporting_facts=()
            )

    def test_duplicate_fact_ids_blocked(self):

        with self.assertRaises(ValidationError):

            self.context(
                supporting_facts=(
                    self.fact_one,
                    self.fact_one,
                )
            )

    def test_blank_required_text_blocked(self):

        for field in (
            "destination_name",
            "category_name",
            "page_text",
            "illustration_prompt",
        ):

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.context(
                        **{field: "   "}
                    )

    def test_invalid_age_band(self):

        with self.assertRaises(ValidationError):

            self.context(
                age_band="11-12"
            )

    def test_age_specific_fact_limit(self):

        fact_three = IllustrationSupportingFact(

            fact_id=uuid.uuid4(),

            knowledge_source_id=self.source_id,

            fact_fingerprint="c" * 64,

            fact_text="Jaipur is Rajasthan's capital.",
        )

        with self.assertRaises(ValidationError):

            self.context(
                age_band="4-6",
                supporting_facts=(
                    self.fact_one,
                    self.fact_two,
                    fact_three,
                ),
            )

    def test_invalid_context_object(self):

        with self.assertRaises(
            IllustrationPromptError
        ):

            build_illustration_prompt(
                self.context_data
            )

    def test_target_image_configuration(self):

        result = build_illustration_prompt(
            self.context()
        )

        self.assertEqual(
            result.target_width,
            1024,
        )

        self.assertEqual(
            result.target_height,
            768,
        )

        self.assertEqual(
            result.aspect_ratio,
            "4:3",
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)