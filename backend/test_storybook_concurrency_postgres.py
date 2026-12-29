import unittest
import uuid

from concurrent.futures import ThreadPoolExecutor

from dataclasses import replace

from datetime import datetime, timezone

from threading import Barrier

from sqlalchemy import delete, func, or_, select, text

import test_storybook_persistence_postgres as persistence_tests

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.models import (
    KnowledgeSource,
    KnowledgeFact,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.storybook_knowledge import (
    generate_fact_fingerprint,
)

from app.services.storybook_validation import (
    StorybookValidationError,
    validate_storybook_candidate,
)

from app.services.storybook_persistence import (
    persist_storybook,
)


class TestStorybookConcurrencyPostgres(
    persistence_tests.TestStorybookPersistencePostgres
):

    def setUp(self):

        self.extra_source_id = uuid.uuid4()

        super().setUp()

    # ------------------------------------
    # Test-specific cleanup
    # ------------------------------------

    def cleanup_records(self):

        if verify_test_database() != "explore_india_test":

            raise RuntimeError(
                "Unsafe concurrency cleanup database."
            )

        with TestSessionLocal() as db:

            actual_database = db.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != "explore_india_test":

                raise RuntimeError(
                    "Unexpected cleanup database."
                )

            # Delete storybooks before referenced facts.

            db.execute(

                delete(Storybook).where(

                    Storybook.destination_id
                    == self.destination_id
                )
            )

            # Remove fixtures for the independent
            # knowledge source concurrency test.

            db.execute(

                delete(KnowledgeFact).where(

                    KnowledgeFact.knowledge_source_id
                    == self.extra_source_id
                )
            )

            db.execute(

                delete(KnowledgeSource).where(

                    KnowledgeSource.id
                    == self.extra_source_id
                )
            )

            db.commit()

        super().cleanup_records()

    # ------------------------------------
    # Concurrent persistence helper
    # ------------------------------------

    def run_concurrent_persistence(
        self,
        generations,
    ):

        barrier = Barrier(
            len(generations)
        )

        def worker(generation):

            # Each worker owns its own database session.
            # Sessions are never shared between threads.

            with TestSessionLocal() as worker_db:

                actual_database = worker_db.execute(
                    text("SELECT current_database()")
                ).scalar_one()

                if actual_database != "explore_india_test":

                    raise RuntimeError(
                        "Unsafe concurrency database."
                    )

                worker_db.execute(
                    text(
                        "SET LOCAL lock_timeout = '15s'"
                    )
                )

                worker_db.execute(
                    text(
                        "SET LOCAL statement_timeout = '30s'"
                    )
                )

                # Start persistence together.

                barrier.wait(
                    timeout=15
                )

                return persist_storybook(

                    db=worker_db,

                    generation=generation,
                )

        with ThreadPoolExecutor(

            max_workers=len(generations)

        ) as executor:

            futures = [

                executor.submit(
                    worker,
                    generation,
                )

                for generation in generations
            ]

            results = []

            for future in futures:

                try:

                    results.append(
                        future.result(
                            timeout=60
                        )
                    )

                except Exception as exc:

                    results.append(exc)

        return results

    def assert_all_successful(
        self,
        results,
    ):

        for result in results:

            if isinstance(result, Exception):

                self.fail(
                    f"Concurrent persistence failed: "
                    f"{type(result).__name__}: {result}"
                )

        return results

    # ------------------------------------
    # Verify complete persisted records
    # ------------------------------------

    def assert_complete_draft(
        self,
        result,
    ):

        version_id = uuid.UUID(
            result["story_version_id"]
        )

        with TestSessionLocal() as db:

            version = db.get(
                StoryVersion,
                version_id,
            )

            self.assertIsNotNone(version)

            self.assertEqual(
                version.status,
                "draft",
            )

            self.assertIsNone(
                version.published_at
            )

            pages = db.execute(

                select(StoryPage).where(

                    StoryPage.story_version_id
                    == version_id
                )

            ).scalars().all()

            activities = db.execute(

                select(StoryActivity).where(

                    StoryActivity.story_version_id
                    == version_id
                )

            ).scalars().all()

            page_ids = [
                page.id
                for page in pages
            ]

            activity_ids = [
                activity.id
                for activity in activities
            ]

            fact_count = db.execute(

                select(func.count(StoryFact.id))

                .where(

                    or_(

                        StoryFact.story_page_id.in_(
                            page_ids
                        ),

                        StoryFact.story_activity_id.in_(
                            activity_ids
                        ),
                    )
                )

            ).scalar_one()

            source_count = db.execute(

                select(func.count(StorySource.id))

                .where(

                    or_(

                        StorySource.story_version_id
                        == version_id,

                        StorySource.story_page_id.in_(
                            page_ids
                        ),
                    )
                )

            ).scalar_one()

            self.assertEqual(

                len(pages),

                result["page_count"],
            )

            self.assertEqual(

                len(activities),

                result["activity_count"],
            )

            self.assertEqual(

                fact_count,

                result["fact_reference_count"],
            )

            self.assertEqual(

                source_count,

                result["source_reference_count"],
            )

    # ------------------------------------
    # Simultaneous creation tests
    # ------------------------------------

    def test_two_concurrent_generations(self):

        first = self.generate()

        second = self.generate()

        results = self.assert_all_successful(

            self.run_concurrent_persistence([
                first,
                second,
            ])
        )

        storybook_ids = {

            result["storybook_id"]

            for result in results
        }

        version_ids = {

            result["story_version_id"]

            for result in results
        }

        versions = sorted(

            result["version_number"]

            for result in results
        )

        self.assertEqual(
            len(storybook_ids),
            1,
        )

        self.assertEqual(
            len(version_ids),
            2,
        )

        self.assertEqual(
            versions,
            [1, 2],
        )

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            2,
        )

        for result in results:

            self.assert_complete_draft(
                result
            )

    def test_four_concurrent_generations(self):

        generations = [
            self.generate()
            for _ in range(4)
        ]

        results = self.assert_all_successful(

            self.run_concurrent_persistence(
                generations
            )
        )

        self.assertEqual(

            {
                result["version_number"]
                for result in results
            },

            {1, 2, 3, 4},
        )

        self.assertEqual(

            len({
                result["storybook_id"]
                for result in results
            }),

            1,
        )

        self.assertEqual(
            self.count_versions(),
            4,
        )

        for result in results:

            self.assert_complete_draft(
                result
            )

    def test_concurrent_versions_for_existing_storybook(self):

        initial = self.persist()

        generations = [
            self.generate(),
            self.generate(),
        ]

        results = self.assert_all_successful(

            self.run_concurrent_persistence(
                generations
            )
        )

        self.assertEqual(

            {
                result["version_number"]
                for result in results
            },

            {2, 3},
        )

        for result in results:

            self.assertEqual(

                result["storybook_id"],

                initial["storybook_id"],
            )

            self.assert_complete_draft(
                result
            )

        self.assertEqual(
            self.count_versions(),
            3,
        )

    def test_concurrent_different_age_bands(self):

        younger = self.generate()

        older_selection = replace(

            younger.selection,

            age_band="7-8",
        )

        # Build a candidate that satisfies the
        # 7-8 age band's minimum page and activity limits.

        payload = younger.candidate.model_dump(
            mode="json"
        )

        extra_page = dict(
            payload["pages"][0]
        )

        extra_page["page_number"] = 5

        extra_page["page_text"] = (
            "Let us remember our journey. "
            + older_selection.facts[0].fact_text
        )

        payload["pages"].append(
            extra_page
        )

        extra_activity = dict(
            payload["activities"][0]
        )

        extra_activity["sequence"] = 2

        extra_activity["page_number"] = None

        extra_activity["question"] = (
            "Which fact should we remember "
            "from our journey?"
        )

        payload["activities"].append(
            extra_activity
        )

        older_candidate = (
            StorybookGenerationResponse.model_validate(
                payload
            )
        )

        older_report = validate_storybook_candidate(

            candidate=older_candidate,

            selection=older_selection,
        )

        older = replace(

            younger,

            selection=older_selection,

            candidate=older_candidate,

            validation_report=older_report,
        )

        results = self.assert_all_successful(

            self.run_concurrent_persistence([
                younger,
                older,
            ])
        )

        self.assertEqual(

            {
                result["age_band"]
                for result in results
            },

            {"4-6", "7-8"},
        )

        for result in results:

            self.assertEqual(
                result["version_number"],
                1,
            )

            self.assert_complete_draft(
                result
            )

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            2,
        )

    # ------------------------------------
    # Independent source lock sets
    # ------------------------------------

    def test_concurrent_disjoint_knowledge_sources(self):

        first = self.generate()

        new_selected_facts = []

        # Create a second simulated approved source
        # with its own independent knowledge facts.
        #
        # This makes the concurrent requests acquire
        # distinct source and fact row locks.

        with TestSessionLocal() as db:

            original_source = db.get(

                KnowledgeSource,

                self.source_id,
            )

            source_values = {

                column.name: getattr(

                    original_source,

                    column.name,
                )

                for column in
                KnowledgeSource.__table__.columns

                if column.name != "id"
            }

            new_source = KnowledgeSource(

                id=self.extra_source_id,

                **source_values,
            )

            db.add(new_source)

            db.flush()

            for selected in first.selection.facts:

                original_fact = db.get(

                    KnowledgeFact,

                    selected.fact_id,
                )

                fact_values = {

                    column.name: getattr(

                        original_fact,

                        column.name,
                    )

                    for column in
                    KnowledgeFact.__table__.columns

                    if column.name not in {
                        "id",
                        "knowledge_source_id",
                    }
                }

                new_fact = KnowledgeFact(

                    id=uuid.uuid4(),

                    knowledge_source_id=(
                        self.extra_source_id
                    ),

                    **fact_values,
                )

                db.add(new_fact)

                db.flush()

                new_selected_facts.append(

                    replace(

                        selected,

                        fact_id=new_fact.id,

                        source_id=self.extra_source_id,

                        fact_fingerprint=(
                            generate_fact_fingerprint(
                                new_fact
                            )
                        ),
                    )
                )

            db.commit()

        second_selection = replace(

            first.selection,

            facts=tuple(new_selected_facts),

            selected_at=datetime.now(timezone.utc),
        )

        second_candidate = self.build_candidate(
            second_selection
        )

        second_report = validate_storybook_candidate(

            candidate=second_candidate,

            selection=second_selection,
        )

        second = replace(

            first,

            selection=second_selection,

            candidate=second_candidate,

            validation_report=second_report,

            generated_at=datetime.now(timezone.utc),
        )

        results = self.assert_all_successful(

            self.run_concurrent_persistence([
                first,
                second,
            ])
        )

        self.assertEqual(

            {
                result["version_number"]
                for result in results
            },

            {1, 2},
        )

        self.assertEqual(

            len({
                result["storybook_id"]
                for result in results
            }),

            1,
        )

        self.assertEqual(
            self.count_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_versions(),
            2,
        )

        for result in results:

            self.assert_complete_draft(
                result
            )

    # ------------------------------------
    # Failure isolation
    # ------------------------------------

    def test_failed_concurrent_request_isolated(self):

        valid_generation = self.generate()

        invalid_generation = self.generate()

        invalid_generation.candidate.pages[0].page_text = (
            " ".join(["word"] * 31)
        )

        results = self.run_concurrent_persistence([

            valid_generation,

            invalid_generation,
        ])

        successful = [

            result

            for result in results

            if isinstance(result, dict)
        ]

        failed = [

            result

            for result in results

            if isinstance(result, Exception)
        ]

        self.assertEqual(
            len(successful),
            1,
        )

        self.assertEqual(
            len(failed),
            1,
        )

        self.assertIsInstance(

            failed[0],

            StorybookValidationError,
        )

        self.assertEqual(

            successful[0]["version_number"],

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

        self.assert_complete_draft(
            successful[0]
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)