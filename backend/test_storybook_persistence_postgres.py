import unittest

from dataclasses import replace

from unittest.mock import patch

from sqlalchemy import delete, func, select, text

import test_storybook_generation_postgres as generation_tests

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.models import (
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)

from app.services.storybook_generation import (
    StorybookKnowledgeChangedError,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.services.storybook_persistence import (
    StorybookPersistenceError,
    persist_storybook,
)


class TestStorybookPersistencePostgres(
    generation_tests.TestStorybookGenerationPostgres
):

    # ------------------------------------
    # Test cleanup
    # ------------------------------------

    def cleanup_records(self):

        if verify_test_database() != "explore_india_test":

            raise RuntimeError(
                "Unsafe persistence cleanup database."
            )

        # Remove persisted storybooks first.
        #
        # PostgreSQL cascades deletion to versions,
        # pages, activities and supporting references.

        with TestSessionLocal() as db:

            actual_database = db.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != "explore_india_test":

                raise RuntimeError(
                    "Unexpected cleanup database."
                )

            db.execute(

                delete(Storybook).where(

                    Storybook.destination_id
                    == self.destination_id
                )
            )

            db.commit()

        # Reuse existing knowledge-fixture cleanup.

        super().cleanup_records()

    # ------------------------------------
    # Helper functions
    # ------------------------------------

    def persist(self, generation=None):

        if generation is None:

            generation = self.generate()

        return persist_storybook(

            db=self.db,

            generation=generation,
        )

    def count_storybooks(self):

        return self.db.execute(

            select(func.count(Storybook.id))

            .where(

                Storybook.destination_id
                == self.destination_id
            )

        ).scalar_one()

    def count_versions(self):

        return self.db.execute(

            select(func.count(StoryVersion.id))

            .join(

                Storybook,

                StoryVersion.storybook_id
                == Storybook.id,
            )

            .where(

                Storybook.destination_id
                == self.destination_id
            )

        ).scalar_one()

    def get_saved_version(self, result):

        version_id = result["story_version_id"]

        import uuid

        return self.db.get(

            StoryVersion,

            uuid.UUID(version_id),
        )

    # ------------------------------------
    # Successful persistence
    # ------------------------------------

    def test_actual_storybook_persistence(self):

        result = self.persist()

        self.assertEqual(
            result["status"],
            "draft",
        )

        self.assertEqual(
            result["version_number"],
            1,
        )

        self.assertEqual(
            result["page_count"],
            4,
        )

        self.assertEqual(
            result["activity_count"],
            1,
        )

        self.assertEqual(
            result["fact_reference_count"],
            5,
        )

        self.assertEqual(
            result["source_reference_count"],
            5,
        )

        self.assertEqual(
            result["distinct_source_count"],
            1,
        )

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            1,
        )

    def test_saved_version_metadata(self):

        generation = self.generate()

        result = self.persist(
            generation
        )

        version = self.get_saved_version(
            result
        )

        self.assertEqual(

            version.title,

            generation.candidate.title,
        )

        self.assertEqual(

            version.description,

            generation.candidate.description,
        )

        self.assertEqual(

            version.generated_at,

            generation.generated_at,
        )

        self.assertEqual(
            version.age_band,
            "4-6",
        )

        self.assertEqual(
            version.language_code,
            "en",
        )

    def test_draft_review_fields_are_empty(self):

        result = self.persist()

        version = self.get_saved_version(
            result
        )

        self.assertEqual(
            version.status,
            "draft",
        )

        self.assertIsNone(version.submitted_at)

        self.assertIsNone(version.reviewed_by)

        self.assertIsNone(version.reviewed_at)

        self.assertIsNone(version.review_notes)

        self.assertIsNone(version.published_by)

        self.assertIsNone(version.published_at)

        self.assertTrue(
            result["requires_human_review"]
        )

    def test_story_pages_persisted(self):

        generation = self.generate()

        result = self.persist(
            generation
        )

        version = self.get_saved_version(
            result
        )

        pages = self.db.execute(

            select(StoryPage)

            .where(

                StoryPage.story_version_id
                == version.id
            )

            .order_by(
                StoryPage.page_number
            )

        ).scalars().all()

        self.assertEqual(
            len(pages),
            4,
        )

        for stored, candidate in zip(

            pages,

            generation.candidate.pages,
        ):

            self.assertEqual(

                stored.page_number,

                candidate.page_number,
            )

            self.assertEqual(

                stored.page_text,

                candidate.page_text,
            )

            self.assertEqual(

                stored.illustration_prompt,

                candidate.illustration_prompt,
            )

            self.assertEqual(

                stored.alt_text,

                candidate.alt_text,
            )

            self.assertIsNone(
                stored.illustration_url
            )

            self.assertIsNone(
                stored.narration_url
            )

            self.assertEqual(

                stored.narration_status,

                "not_available",
            )

    def test_activity_persisted(self):

        generation = self.generate()

        result = self.persist(
            generation
        )

        version = self.get_saved_version(
            result
        )

        activity = self.db.execute(

            select(StoryActivity).where(

                StoryActivity.story_version_id
                == version.id
            )

        ).scalar_one()

        original = generation.candidate.activities[0]

        self.assertEqual(

            activity.activity_type,

            original.activity_type,
        )

        self.assertEqual(

            activity.content["question"],

            original.question,
        )

        self.assertEqual(

            activity.content["options"],

            original.options,
        )

        self.assertEqual(

            activity.content["correct_option_index"],

            original.correct_option_index,
        )

        self.assertEqual(

            activity.content["explanation"],

            original.explanation,
        )

        linked_page = self.db.get(

            StoryPage,

            activity.page_id,
        )

        self.assertEqual(
            linked_page.page_number,
            original.page_number,
        )

    def test_end_of_story_activity_persisted(self):

        generation = self.generate()

        generation.candidate.activities[
            0
        ].page_number = None

        result = self.persist(
            generation
        )

        version = self.get_saved_version(
            result
        )

        activity = self.db.execute(

            select(StoryActivity).where(

                StoryActivity.story_version_id
                == version.id
            )

        ).scalar_one()

        self.assertIsNone(
            activity.page_id
        )

    def test_exact_fact_references_persisted(self):

        generation = self.generate()

        self.persist(generation)

        references = self.db.execute(

            select(StoryFact).where(

                StoryFact.knowledge_fact_id.in_(
                    self.fact_ids
                )
            )

        ).scalars().all()

        lookup = {

            fact.fact_id: fact

            for fact in generation.selection.facts
        }

        self.assertEqual(
            len(references),
            5,
        )

        page_references = [

            reference

            for reference in references

            if reference.story_page_id is not None
        ]

        activity_references = [

            reference

            for reference in references

            if reference.story_activity_id is not None
        ]

        self.assertEqual(
            len(page_references),
            4,
        )

        self.assertEqual(
            len(activity_references),
            1,
        )

        for reference in references:

            original = lookup[
                reference.knowledge_fact_id
            ]

            self.assertEqual(

                reference.fact_fingerprint,

                original.fact_fingerprint,
            )

        expected_page_links = {

            (
                page.page_number,

                fact_id,
            )

            for page in generation.candidate.pages

            for fact_id in page.fact_ids
        }

        actual_page_links = {

            (
                self.db.get(
                    StoryPage,
                    reference.story_page_id,
                ).page_number,

                reference.knowledge_fact_id,
            )

            for reference in page_references
        }

        self.assertEqual(

            actual_page_links,

            expected_page_links,
        )

    def test_source_snapshots_persisted(self):

        self.persist()

        references = self.db.execute(

            select(StorySource).where(

                StorySource.knowledge_source_id
                == self.source_id
            )

        ).scalars().all()

        self.assertEqual(
            len(references),
            5,
        )

        version_references = [

            reference

            for reference in references

            if reference.story_version_id is not None
        ]

        self.assertEqual(
            len(version_references),
            1,
        )

        for reference in references:

            self.assertEqual(

                reference.publisher_snapshot,

                "Simulated Test Publisher",
            )

            self.assertEqual(

                reference.license_name_snapshot,

                "Simulated test licence",
            )

            self.assertEqual(

                reference.source_url_snapshot,

                self.source_url,
            )

            self.assertTrue(
                reference.attribution_required_snapshot
            )

            self.assertEqual(

                reference.attribution_text_snapshot,

                "Credit: Simulated Publisher",
            )

            self.assertIsNotNone(
                reference.permission_reviewed_at_snapshot
            )

    def test_historical_source_snapshot_preserved(self):

        result = self.persist()

        version = self.get_saved_version(
            result
        )

        version_id = version.id

        self.db.rollback()

        self.change_source(

            attribution_text="Updated attribution."
        )

        reference = self.db.execute(

            select(StorySource).where(

                StorySource.story_version_id
                == version_id
            )

        ).scalar_one()

        self.assertEqual(

            reference.attribution_text_snapshot,

            "Credit: Simulated Publisher",
        )

    # ------------------------------------
    # Version allocation
    # ------------------------------------

    def test_new_generation_creates_next_version(self):

        first = self.persist()

        second = self.persist()

        self.assertEqual(

            first["storybook_id"],

            second["storybook_id"],
        )

        self.assertNotEqual(

            first["story_version_id"],

            second["story_version_id"],
        )

        self.assertEqual(
            first["version_number"],
            1,
        )

        self.assertEqual(
            second["version_number"],
            2,
        )

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            2,
        )

    def test_existing_version_title_preserved(self):

        first_generation = self.generate()

        first_title = first_generation.candidate.title

        first = self.persist(
            first_generation
        )

        second_generation = self.generate()

        second_generation.candidate.title = (
            "Our Updated Magical Adventure"
        )

        second = self.persist(
            second_generation
        )

        first_version = self.get_saved_version(
            first
        )

        second_version = self.get_saved_version(
            second
        )

        self.assertEqual(

            first_version.title,

            first_title,
        )

        self.assertEqual(

            second_version.title,

            "Our Updated Magical Adventure",
        )

        self.assertEqual(

            first_version.storybook_id,

            second_version.storybook_id,
        )

    # ------------------------------------
    # Persistence permission enforcement
    # ------------------------------------

    def test_revoked_source_blocks_persistence(self):

        generation = self.generate()

        self.change_source(
            verification_status="rejected"
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

    def test_modified_fact_blocks_persistence(self):

        generation = self.generate()

        self.change_fact(
            fact_text="Modified educational fact."
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

    def test_modified_attribution_blocks_persistence(self):

        generation = self.generate()

        self.change_source(
            attribution_text="New attribution requirement."
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

    def test_invalid_candidate_blocks_persistence(self):

        generation = self.generate()

        generation.candidate.pages[0].page_text = (
            " ".join(["word"] * 31)
        )

        with self.assertRaises(
            StorybookValidationError
        ):

            self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

    def test_invalid_generation_status_blocked(self):

        generation = self.generate()

        invalid_generation = replace(

            generation,

            status="published",
        )

        with self.assertRaises(
            StorybookPersistenceError
        ):

            self.persist(invalid_generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

    # ------------------------------------
    # Atomic transaction rollback
    # ------------------------------------

    def test_atomic_rollback_on_persistence_failure(self):

        generation = self.generate()

        with patch(

            "app.services.storybook_persistence."
            "create_source_reference",

            side_effect=RuntimeError(
                "Simulated persistence failure."
            ),

        ):

            with self.assertRaises(RuntimeError):

                self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_versions(),
            0,
        )

        fact_count = self.db.execute(

            select(func.count(StoryFact.id))

            .where(

                StoryFact.knowledge_fact_id.in_(
                    self.fact_ids
                )
            )

        ).scalar_one()

        self.assertEqual(fact_count, 0)

    def test_failed_new_version_preserves_existing_version(self):

        first = self.persist()

        generation = self.generate()

        with patch(

            "app.services.storybook_persistence."
            "create_source_reference",

            side_effect=RuntimeError(
                "Simulated second-version failure."
            ),

        ):

            with self.assertRaises(RuntimeError):

                self.persist(generation)

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            1,
        )

        second = self.persist()

        self.assertEqual(

            first["storybook_id"],

            second["storybook_id"],
        )

        self.assertEqual(
            second["version_number"],
            2,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)