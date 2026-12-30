import unittest
import uuid

from types import SimpleNamespace

from unittest.mock import MagicMock, patch

from app.models import (
    Destination,
    LearningCategory,
    StoryPage,
    StoryVersion,
    Storybook,
)

from app.services.illustration_context import (
    IllustrationContextError,
    IllustrationPageNotFoundError,
    load_illustration_page_context,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    build_illustration_prompt,
)


MODULE = "app.services.illustration_context"


class TestIllustrationContext(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.page_id = uuid.uuid4()

        self.version_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.fact_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.fingerprint = "a" * 64

        self.page = SimpleNamespace(

            id=self.page_id,

            story_version_id=self.version_id,

            page_number=1,

            page_text=(
                "Our magical train visits Rajasthan."
            ),

            illustration_prompt=(
                "A colourful magical train."
            ),
        )

        self.version = SimpleNamespace(

            id=self.version_id,

            storybook_id=self.storybook_id,

            age_band="4-6",

            language_code="en",

            status="draft",
        )

        self.storybook = SimpleNamespace(

            id=self.storybook_id,

            destination_id=self.destination_id,

            category_id=self.category_id,
        )

        self.destination = SimpleNamespace(

            id=self.destination_id,

            name="Rajasthan",

            is_active=True,
        )

        self.category = SimpleNamespace(

            id=self.category_id,

            name="Geography",
        )

        self.fact = SimpleNamespace(

            id=self.fact_id,

            destination_id=self.destination_id,

            category_id=self.category_id,

            knowledge_source_id=self.source_id,

            fact_text=(
                "Rajasthan is a state in India."
            ),
        )

        self.source = SimpleNamespace(

            id=self.source_id,
        )

        self.fact_reference = SimpleNamespace(

            story_page_id=self.page_id,

            story_activity_id=None,

            knowledge_fact_id=self.fact_id,

            fact_fingerprint=self.fingerprint,
        )

        self.source_reference = SimpleNamespace(

            story_page_id=self.page_id,

            story_version_id=None,

            knowledge_source_id=self.source_id,
        )

        self.readiness = SimpleNamespace(

            story_version_id=self.version_id,

            storybook_id=self.storybook_id,

            age_band="4-6",

            language_code="en",

            fact_ids=(self.fact_id,),

            source_ids=(self.source_id,),

            validation_report=SimpleNamespace(
                is_valid=True
            ),
        )

        self.records = {

            (StoryPage, self.page_id):
                self.page,

            (StoryVersion, self.version_id):
                self.version,

            (Storybook, self.storybook_id):
                self.storybook,

            (Destination, self.destination_id):
                self.destination,

            (LearningCategory, self.category_id):
                self.category,
        }

        self.db.get.side_effect = (
            self.mock_get
        )

        self.fact_query = MagicMock()

        self.fact_query.all.return_value = [

            (

                self.fact_reference,

                self.fact,

                self.source,
            ),

        ]

        self.source_query = MagicMock()

        self.source_query.scalars.return_value.all.return_value = [

            self.source_reference

        ]

        self.db.execute.side_effect = [

            self.fact_query,

            self.source_query,
        ]

        self.mock_readiness = self.start_patch(

            "validate_storybook_readiness",

            return_value=self.readiness,
        )

        self.mock_eligibility = self.start_patch(

            "is_fact_eligible_for_storybooks",

            return_value=True,
        )

        self.mock_fingerprint = self.start_patch(

            "generate_fact_fingerprint",

            return_value=self.fingerprint,
        )

        self.mock_snapshot = self.start_patch(

            "validate_source_snapshot",

            return_value=None,
        )

    def start_patch(
        self,
        name,
        **kwargs,
    ):

        patcher = patch(

            f"{MODULE}.{name}",

            **kwargs,
        )

        mock = patcher.start()

        self.addCleanup(
            patcher.stop
        )

        return mock

    def mock_get(
        self,
        model,
        record_id,
        **kwargs,
    ):

        return self.records.get(

            (model, record_id)

        )

    def load(self):

        return load_illustration_page_context(

            self.db,

            self.page_id,
        )

    def test_valid_page_context(self):

        context = self.load()

        self.assertIsInstance(

            context,

            IllustrationPageContext,
        )

        self.assertEqual(

            context.destination_name,

            "Rajasthan",
        )

        self.assertEqual(

            context.supporting_facts[0].fact_id,

            self.fact_id,
        )

    def test_context_works_with_prompt_builder(self):

        context = self.load()

        result = build_illustration_prompt(
            context
        )

        self.assertEqual(

            result.story_page_id,

            self.page_id,
        )

        self.assertEqual(

            len(result.page_context_fingerprint),

            64,
        )

    def test_readiness_does_not_require_illustrations(self):

        self.load()

        self.mock_readiness.assert_called_once_with(

            db=self.db,

            story_version_id=self.version_id,

            require_illustrations=False,
        )

    def test_invalid_page_identifier(self):

        with self.assertRaises(
            IllustrationContextError
        ):

            load_illustration_page_context(

                self.db,

                "invalid",
            )

    def test_missing_page(self):

        del self.records[
            (StoryPage, self.page_id)
        ]

        with self.assertRaises(
            IllustrationPageNotFoundError
        ):

            self.load()

    def test_missing_version(self):

        del self.records[
            (StoryVersion, self.version_id)
        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_non_draft_versions_blocked(self):

        for status in (

            "pending_review",

            "approved",

            "published",

            "rejected",

            "withdrawn",
        ):

            with self.subTest(status=status):

                self.version.status = status

                with self.assertRaises(
                    IllustrationContextError
                ):

                    self.load()

        self.mock_readiness.assert_not_called()

    def test_readiness_failure_blocks_context(self):

        self.mock_readiness.side_effect = (
            ValueError("Invalid storybook")
        )

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_invalid_validation_report(self):

        self.readiness.validation_report.is_valid = False

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_inactive_destination_blocked(self):

        self.destination.is_active = False

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_missing_category(self):

        del self.records[
            (LearningCategory, self.category_id)
        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_missing_page_facts(self):

        self.fact_query.all.return_value = []

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_missing_knowledge_fact(self):

        self.fact_query.all.return_value = [

            (

                self.fact_reference,

                None,

                self.source,
            ),

        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_missing_knowledge_source(self):

        self.fact_query.all.return_value = [

            (

                self.fact_reference,

                self.fact,

                None,
            ),

        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_ineligible_knowledge_fact(self):

        self.mock_eligibility.return_value = False

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_changed_fact_fingerprint(self):

        self.mock_fingerprint.return_value = "b" * 64

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_wrong_fact_destination(self):

        self.fact.destination_id = uuid.uuid4()

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_wrong_fact_category(self):

        self.fact.category_id = uuid.uuid4()

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_duplicate_fact_reference(self):

        self.fact_query.all.return_value = [

            (
                self.fact_reference,
                self.fact,
                self.source,
            ),

            (
                self.fact_reference,
                self.fact,
                self.source,
            ),
        ]

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_missing_source_attribution(self):

        self.source_query.scalars.return_value.all.return_value = []

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_changed_source_snapshot(self):

        self.mock_snapshot.side_effect = (
            ValueError("Source metadata changed")
        )

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_empty_illustration_guidance_blocked(self):

        self.page.illustration_prompt = "   "

        with self.assertRaises(
            IllustrationContextError
        ):

            self.load()

    def test_read_only_context_loading(self):

        self.load()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.flush.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)