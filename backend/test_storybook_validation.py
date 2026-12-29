import unittest
import uuid

from copy import deepcopy
from dataclasses import replace, FrozenInstanceError
from datetime import datetime, timezone

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.storybook_config import (
    StorybookConfigurationError,
)

from app.services.storybook_knowledge import (
    StorybookFact,
    StorybookKnowledgeSelection,
)

from app.services.storybook_validation import (
    StorybookValidationError,
    StorybookValidationReport,
    count_words,
    normalize_content,
    inspect_storybook_candidate,
    validate_storybook_candidate,
)


class TestStorybookValidation(unittest.TestCase):

    def setUp(self):

        source_id = uuid.uuid4()

        simulated_facts = [

            "Rajasthan is a state in northwestern India.",

            "Jaipur is the capital of Rajasthan.",

            "The Thar Desert covers a large part "
            "of western Rajasthan.",

            "The Aravalli Range extends across Rajasthan.",

            "Rajasthan shares an international border "
            "with Pakistan.",

            "Mount Abu is a hill station located in Rajasthan.",
        ]

        self.facts = tuple(

            StorybookFact(

                fact_id=uuid.uuid4(),

                fact_text=fact_text,

                fact_fingerprint="a" * 64,

                source_id=source_id,

                source_url=(
                    "https://example.com/simulated-source"
                ),

                publisher="Simulated Publisher",

                source_title="Simulated Geography Source",

                attribution_required=False,

                attribution_text=None,
            )

            for fact_text in simulated_facts
        )

        self.selection = StorybookKnowledgeSelection(

            destination_id=uuid.uuid4(),

            destination_name="Rajasthan",

            category_id=uuid.uuid4(),

            category_name="Geography",

            age_band="4-6",

            language_code="en",

            facts=self.facts,

            selected_at=datetime.now(timezone.utc),
        )

        self.payload = {

            "title": "A Magical Trip to Rajasthan",

            "description": (
                "Join our young explorer on a magical "
                "train ride to discover Rajasthan."
            ),

            "pages": [

                {
                    "page_number": 1,

                    "page_text": (
                        "Hop on the magical train! We are "
                        "traveling to Rajasthan, a state "
                        "in northwestern India."
                    ),

                    "illustration_prompt": (
                        "A friendly child waving from "
                        "the magical train."
                    ),

                    "alt_text": (
                        "A child looking out of a train window."
                    ),

                    "fact_ids": [
                        str(self.facts[0].fact_id)
                    ],
                },

                {
                    "page_number": 2,

                    "page_text": (
                        "Our train stops in Jaipur. "
                        "It is the capital city of Rajasthan. "
                        "Everything looks so bright!"
                    ),

                    "illustration_prompt": (
                        "The magical train arriving "
                        "at a colourful city station."
                    ),

                    "alt_text": (
                        "A train arriving at a city station."
                    ),

                    "fact_ids": [
                        str(self.facts[1].fact_id)
                    ],
                },

                {
                    "page_number": 3,

                    "page_text": (
                        "Look out the window! The Thar Desert "
                        "covers a large part of western Rajasthan."
                    ),

                    "illustration_prompt": (
                        "The magical train passing "
                        "through a fictional desert scene."
                    ),

                    "alt_text": (
                        "A desert viewed from a train."
                    ),

                    "fact_ids": [
                        str(self.facts[2].fact_id)
                    ],
                },

                {
                    "page_number": 4,

                    "page_text": (
                        "The train climbs higher. "
                        "We see the Aravalli Range, "
                        "which stretches across the state."
                    ),

                    "illustration_prompt": (
                        "The magical train travelling "
                        "near illustrated hills."
                    ),

                    "alt_text": (
                        "A train travelling near hills."
                    ),

                    "fact_ids": [
                        str(self.facts[3].fact_id)
                    ],
                },
            ],

            "activities": [

                {
                    "sequence": 1,

                    "page_number": 2,

                    "activity_type": "multiple_choice",

                    "question": (
                        "What is the capital of Rajasthan?"
                    ),

                    "options": [
                        "Jaipur",
                        "Delhi",
                        "Mumbai",
                    ],

                    "correct_option_index": 0,

                    "explanation": (
                        "Jaipur is the capital of Rajasthan."
                    ),

                    "fact_ids": [
                        str(self.facts[1].fact_id)
                    ],
                },

                {
                    "sequence": 2,

                    "page_number": 3,

                    "activity_type": "true_false",

                    "question": (
                        "The Thar Desert is found in Rajasthan."
                    ),

                    "options": [
                        "True",
                        "False",
                    ],

                    "correct_option_index": 0,

                    "explanation": (
                        "The Thar Desert covers a large "
                        "part of western Rajasthan."
                    ),

                    "fact_ids": [
                        str(self.facts[2].fact_id)
                    ],
                },
            ],
        }

    def build_candidate(self, payload=None):

        return StorybookGenerationResponse.model_validate(

            deepcopy(
                self.payload
                if payload is None
                else payload
            )
        )

    def inspect_candidate(
        self,
        payload=None,
        selection=None,
    ):

        return inspect_storybook_candidate(

            self.build_candidate(payload),

            self.selection
            if selection is None
            else selection,
        )

    def assert_issue(
        self,
        expected_code,
        payload=None,
        selection=None,
    ):

        report = self.inspect_candidate(

            payload=payload,

            selection=selection,
        )

        self.assertFalse(
            report.is_valid
        )

        self.assertIn(
            expected_code,
            [
                issue.code
                for issue in report.issues
            ],
        )

        return report

    # ------------------------------------
    # Valid storybook and report
    # ------------------------------------

    def test_valid_storybook(self):

        report = self.inspect_candidate()

        self.assertIsInstance(
            report,
            StorybookValidationReport,
        )

        self.assertTrue(report.is_valid)

        self.assertEqual(report.issues, ())

    def test_validation_report_statistics(self):

        report = self.inspect_candidate()

        self.assertEqual(report.page_count, 4)

        self.assertEqual(report.activity_count, 2)

        self.assertEqual(
            report.page_word_counts,
            (15, 16, 14, 14),
        )

        self.assertEqual(
            report.distinct_fact_count,
            4,
        )

    def test_human_review_always_required(self):

        report = self.inspect_candidate()

        self.assertTrue(
            report.requires_human_review
        )

    def test_report_is_immutable(self):

        report = self.inspect_candidate()

        with self.assertRaises(FrozenInstanceError):

            report.is_valid = False

    def test_valid_candidate_accepted(self):

        report = validate_storybook_candidate(

            self.build_candidate(),

            self.selection,
        )

        self.assertTrue(report.is_valid)

    # ------------------------------------
    # Utility functions
    # ------------------------------------

    def test_word_count(self):

        self.assertEqual(
            count_words("Our magical train has arrived."),
            5,
        )

        self.assertEqual(
            count_words("  Hello   explorer!  "),
            2,
        )

        self.assertEqual(
            count_words(""),
            0,
        )

    def test_content_normalization(self):

        self.assertEqual(
            normalize_content("  HELLO   Explorer "),
            "hello explorer",
        )

    # ------------------------------------
    # Age-specific limits
    # ------------------------------------

    def test_insufficient_pages(self):

        self.payload["pages"].pop()

        self.assert_issue(
            "page_count"
        )

    def test_excessive_pages(self):

        for page_number in (5, 6, 7):

            page = deepcopy(
                self.payload["pages"][0]
            )

            page["page_number"] = page_number

            page["page_text"] = (
                f"Simulated educational page {page_number}."
            )

            self.payload["pages"].append(page)

        self.assert_issue(
            "page_count"
        )

    def test_page_word_limit(self):

        self.payload["pages"][0]["page_text"] = (
            " ".join(
                ["word"] * 31
            )
        )

        self.assert_issue(
            "page_word_limit"
        )

    def test_exact_word_limit_allowed(self):

        self.payload["pages"][0]["page_text"] = (
            " ".join(
                ["word"] * 30
            )
        )

        report = self.inspect_candidate()

        self.assertTrue(report.is_valid)

    def test_page_fact_limit(self):

        self.payload["pages"][0]["fact_ids"] = [

            str(self.facts[0].fact_id),

            str(self.facts[1].fact_id),

            str(self.facts[2].fact_id),
        ]

        self.assert_issue(
            "page_fact_limit"
        )

    def test_excessive_activities(self):

        activity = deepcopy(
            self.payload["activities"][0]
        )

        activity["sequence"] = 3

        activity["question"] = (
            "Which city is our capital-city stop?"
        )

        self.payload["activities"].append(
            activity
        )

        self.assert_issue(
            "activity_count"
        )

    def test_insufficient_activities_for_age_band(self):

        selection = replace(
            self.selection,
            age_band="7-8",
        )

        self.payload["activities"].pop()

        page = deepcopy(
            self.payload["pages"][0]
        )

        page["page_number"] = 5

        page["page_text"] = (
            "Mount Abu is a hill station in Rajasthan."
        )

        page["fact_ids"] = [
            str(self.facts[5].fact_id),
        ]

        self.payload["pages"].append(page)

        self.assert_issue(

            "activity_count",

            selection=selection,
        )

    def test_activity_fact_limit(self):

        self.payload["activities"][0]["fact_ids"] = [

            str(self.facts[0].fact_id),

            str(self.facts[1].fact_id),

            str(self.facts[2].fact_id),
        ]

        self.assert_issue(
            "activity_fact_limit"
        )

    # ------------------------------------
    # Supporting fact validation
    # ------------------------------------

    def test_unknown_page_fact(self):

        self.payload["pages"][0]["fact_ids"] = [
            str(uuid.uuid4())
        ]

        self.assert_issue(
            "unknown_page_fact"
        )

    def test_unknown_activity_fact(self):

        self.payload["activities"][0]["fact_ids"] = [
            str(uuid.uuid4())
        ]

        self.assert_issue(
            "unknown_activity_fact"
        )

    def test_future_page_fact_blocked(self):

        self.payload["activities"][0][
            "page_number"
        ] = 1

        self.assert_issue(
            "untaught_activity_fact"
        )

    def test_previously_introduced_fact_allowed(self):

        self.payload["activities"][0][
            "page_number"
        ] = 3

        report = self.inspect_candidate()

        self.assertTrue(
            report.is_valid
        )

    def test_end_of_story_activity_allowed(self):

        self.payload["activities"][0][
            "page_number"
        ] = None

        report = self.inspect_candidate()

        self.assertTrue(
            report.is_valid
        )

    def test_unintroduced_fact_blocked(self):

        self.payload["activities"][0][
            "page_number"
        ] = None

        self.payload["activities"][0]["fact_ids"] = [
            str(self.facts[5].fact_id),
        ]

        self.assert_issue(
            "untaught_activity_fact"
        )

    # ------------------------------------
    # Duplicate detection
    # ------------------------------------

    def test_duplicate_page_text(self):

        self.payload["pages"][1]["page_text"] = (
            self.payload["pages"][0]["page_text"]
            .upper()
        )

        self.assert_issue(
            "duplicate_page_text"
        )

    def test_duplicate_activity_question(self):

        self.payload["activities"][1]["question"] = (
            self.payload["activities"][0]["question"]
            .upper()
        )

        self.assert_issue(
            "duplicate_activity_question"
        )

    # ------------------------------------
    # Knowledge context integrity
    # ------------------------------------

    def test_empty_knowledge_context(self):

        selection = replace(

            self.selection,

            facts=(),
        )

        self.assert_issue(

            "empty_knowledge",

            selection=selection,
        )

    def test_duplicate_context_facts(self):

        selection = replace(

            self.selection,

            facts=self.facts + (
                self.facts[0],
            ),
        )

        self.assert_issue(

            "duplicate_context_fact",

            selection=selection,
        )

    def test_excessive_knowledge_context(self):

        extra_facts = tuple(

            replace(
                self.facts[0],

                fact_id=uuid.uuid4(),

                fact_text=f"Simulated extra fact {index}.",
            )

            for index in range(7)
        )

        selection = replace(

            self.selection,

            facts=self.facts + extra_facts,
        )

        self.assert_issue(

            "context_limit",

            selection=selection,
        )

    # ------------------------------------
    # Basic content hygiene
    # ------------------------------------

    def test_external_links_blocked(self):

        locations = [

            ("title",),

            ("description",),

            ("pages", 0, "page_text"),

            ("pages", 0, "illustration_prompt"),

            ("pages", 0, "alt_text"),

            ("activities", 0, "question"),

            ("activities", 0, "explanation"),

            ("activities", 0, "options", 1),
        ]

        for location in locations:

            with self.subTest(location=location):

                payload = deepcopy(self.payload)

                target = payload

                for key in location[:-1]:

                    target = target[key]

                target[location[-1]] = (
                    "Visit https://example.com"
                )

                self.assert_issue(

                    "external_link",

                    payload=payload,
                )

    def test_email_addresses_blocked(self):

        self.payload["pages"][0]["page_text"] = (
            "Contact example@example.com."
        )

        self.assert_issue(
            "email_address"
        )

    # ------------------------------------
    # Fail-closed validation
    # ------------------------------------

    def test_mutated_candidate_structure_rejected(self):

        candidate = self.build_candidate()

        candidate.pages[0].page_number = 0

        report = inspect_storybook_candidate(

            candidate,

            self.selection,
        )

        self.assertFalse(report.is_valid)

        self.assertEqual(
            report.issues[0].code,
            "invalid_structure",
        )

    def test_invalid_candidate_type(self):

        with self.assertRaises(ValueError):

            inspect_storybook_candidate(

                None,

                self.selection,
            )

    def test_invalid_selection_type(self):

        with self.assertRaises(ValueError):

            inspect_storybook_candidate(

                self.build_candidate(),

                None,
            )

    def test_invalid_age_band(self):

        selection = replace(

            self.selection,

            age_band="11-15",
        )

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.inspect_candidate(
                selection=selection,
            )

    def test_invalid_language(self):

        selection = replace(

            self.selection,

            language_code="unsupported",
        )

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.inspect_candidate(
                selection=selection,
            )

    def test_validation_error_contains_report(self):

        self.payload["pages"][0]["page_text"] = (
            " ".join(
                ["word"] * 31
            )
        )

        with self.assertRaises(
            StorybookValidationError
        ) as ctx:

            validate_storybook_candidate(

                self.build_candidate(),

                self.selection,
            )

        report = ctx.exception.report

        self.assertFalse(
            report.is_valid
        )

        self.assertIn(

            "page_word_limit",

            [
                issue.code
                for issue in report.issues
            ],
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)