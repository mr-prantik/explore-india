import unittest
import uuid

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.models import (
    Destination,
    LearningCategory,
    KnowledgeSource,
    KnowledgeFact,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StoryFact,
)


class TestStoryFactPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":
            raise RuntimeError(
                "Unsafe integration database."
            )

        print(
            "\nStory fact integration database:",
            database_name,
        )

    def setUp(self):

        self.db = TestSessionLocal()

        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)

        actual_database = self.db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":
            raise RuntimeError(
                "Unexpected database connection."
            )

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.source_id = uuid.uuid4()

        self.fact_id = uuid.uuid4()
        self.second_fact_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()
        self.version_id = uuid.uuid4()
        self.page_id = uuid.uuid4()
        self.activity_id = uuid.uuid4()

        self.create_test_records()

    def create_test_records(self):

        destination = Destination(
            id=self.destination_id,
            name=f"Test Destination {self.destination_id}",
            slug=f"test-destination-{self.destination_id}",
            destination_type="state",
            is_active=True,
            is_playable=True,
        )

        category = LearningCategory(
            id=self.category_id,
            name=f"Test Category {self.category_id}",
            slug=f"test-category-{self.category_id}",
            description="Simulated learning category.",
            icon="map",
        )

        source = KnowledgeSource(
            id=self.source_id,
            publisher="Simulated Test Publisher",
            source_title="Simulated Test Source",
            source_url="https://example.com/test-source",
            verification_status="pending",
        )

        self.db.add_all([
            destination,
            category,
            source,
        ])

        self.db.flush()

        fact = KnowledgeFact(
            id=self.fact_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            knowledge_source_id=self.source_id,
            fact_text="Simulated educational fact one.",
            evidence_excerpt="Simulated evidence one.",
            source_locator=source.source_url,
            review_status="pending",
        )

        second_fact = KnowledgeFact(
            id=self.second_fact_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            knowledge_source_id=self.source_id,
            fact_text="Simulated educational fact two.",
            evidence_excerpt="Simulated evidence two.",
            source_locator=source.source_url,
            review_status="pending",
        )

        storybook = Storybook(
            id=self.storybook_id,
            destination_id=self.destination_id,
            category_id=self.category_id,
            title="Simulated Test Storybook",
            description="Database constraint test.",
            status="draft",
        )

        self.db.add_all([
            fact,
            second_fact,
            storybook,
        ])

        self.db.flush()

        version = StoryVersion(
            id=self.version_id,
            storybook_id=self.storybook_id,
            age_band="4-6",
            language_code="en",
            version_number=1,
            status="draft",
        )

        self.db.add(version)
        self.db.flush()

        page = StoryPage(
            id=self.page_id,
            story_version_id=self.version_id,
            page_number=1,
            page_text="Welcome to our simulated journey!",
            narration_status="not_available",
        )

        self.db.add(page)
        self.db.flush()

        activity = StoryActivity(
            id=self.activity_id,
            story_version_id=self.version_id,
            page_id=self.page_id,
            activity_type="multiple_choice",
            content={
                "question": "Which answer is correct?",
                "options": ["A", "B"],
                "correct_answer": "A",
            },
            sequence=1,
        )

        self.db.add(activity)
        self.db.flush()

    def create_reference(
        self,
        fact_id=None,
        page_id=None,
        activity_id=None,
    ):

        reference = StoryFact(
            id=uuid.uuid4(),
            knowledge_fact_id=(
                fact_id if fact_id is not None
                else self.fact_id
            ),
            story_page_id=page_id,
            story_activity_id=activity_id,

            # Placeholder hash for database tests only.
            fact_fingerprint="a" * 64,
        )

        self.db.add(reference)
        self.db.flush()

        return reference

    def count_references(self):

        return self.db.execute(
            select(func.count(StoryFact.id))
            .where(
                StoryFact.knowledge_fact_id.in_([
                    self.fact_id,
                    self.second_fact_id,
                ])
            )
        ).scalar_one()

    def test_valid_page_reference(self):

        reference = self.create_reference(
            page_id=self.page_id,
        )

        self.assertEqual(
            reference.story_page_id,
            self.page_id,
        )

        self.assertIsNone(
            reference.story_activity_id
        )

        self.assertEqual(
            self.count_references(),
            1,
        )

    def test_valid_activity_reference(self):

        reference = self.create_reference(
            activity_id=self.activity_id,
        )

        self.assertEqual(
            reference.story_activity_id,
            self.activity_id,
        )

        self.assertIsNone(reference.story_page_id)

        self.assertEqual(
            self.count_references(),
            1,
        )

    def test_multiple_facts_on_same_page(self):

        self.create_reference(
            fact_id=self.fact_id,
            page_id=self.page_id,
        )

        self.create_reference(
            fact_id=self.second_fact_id,
            page_id=self.page_id,
        )

        self.assertEqual(
            self.count_references(),
            2,
        )

    def test_same_fact_on_page_and_activity(self):

        self.create_reference(
            page_id=self.page_id,
        )

        self.create_reference(
            activity_id=self.activity_id,
        )

        self.assertEqual(
            self.count_references(),
            2,
        )

    def test_duplicate_page_reference(self):

        self.create_reference(
            page_id=self.page_id,
        )

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    page_id=self.page_id,
                )

        self.assertEqual(
            self.count_references(),
            1,
        )

    def test_duplicate_activity_reference(self):

        self.create_reference(
            activity_id=self.activity_id,
        )

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    activity_id=self.activity_id,
                )

        self.assertEqual(
            self.count_references(),
            1,
        )

    def test_missing_target_rejected(self):

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference()

        self.assertEqual(
            self.count_references(),
            0,
        )

    def test_multiple_targets_rejected(self):

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    page_id=self.page_id,
                    activity_id=self.activity_id,
                )

        self.assertEqual(
            self.count_references(),
            0,
        )

    def test_invalid_knowledge_fact_reference(self):

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    fact_id=uuid.uuid4(),
                    page_id=self.page_id,
                )

    def test_invalid_page_reference(self):

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    page_id=uuid.uuid4(),
                )

    def test_invalid_activity_reference(self):

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.create_reference(
                    activity_id=uuid.uuid4(),
                )

    def test_page_delete_cascades(self):

        self.create_reference(
            page_id=self.page_id,
        )

        self.db.execute(
            delete(StoryPage)
            .where(
                StoryPage.id == self.page_id
            )
            .execution_options(
                synchronize_session=False
            )
        )

        self.assertEqual(
            self.count_references(),
            0,
        )

    def test_activity_delete_cascades(self):

        self.create_reference(
            activity_id=self.activity_id,
        )

        self.db.execute(
            delete(StoryActivity)
            .where(
                StoryActivity.id == self.activity_id
            )
            .execution_options(
                synchronize_session=False
            )
        )

        self.assertEqual(
            self.count_references(),
            0,
        )

    def test_referenced_knowledge_fact_delete_blocked(self):

        self.create_reference(
            page_id=self.page_id,
        )

        with self.assertRaises(IntegrityError):

            with self.db.begin_nested():

                self.db.execute(
                    delete(KnowledgeFact)
                    .where(
                        KnowledgeFact.id == self.fact_id
                    )
                    .execution_options(
                        synchronize_session=False
                    )
                )

        self.assertEqual(
            self.count_references(),
            1,
        )

    def test_transaction_rollback(self):

        self.create_reference(
            page_id=self.page_id,
        )

        self.assertEqual(
            self.count_references(),
            1,
        )

        self.db.rollback()

        with TestSessionLocal() as verification_db:

            count = verification_db.execute(
                select(func.count(StoryFact.id))
                .where(
                    StoryFact.knowledge_fact_id
                    == self.fact_id
                )
            ).scalar_one()

            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)