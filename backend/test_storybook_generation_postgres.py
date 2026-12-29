import unittest
import uuid

from datetime import datetime, timedelta, timezone

from unittest.mock import MagicMock, patch

from sqlalchemy import delete, func, select, text

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.models import (
    Parent,
    Destination,
    LearningCategory,
    KnowledgeSource,
    KnowledgeFact,
    Storybook,
)

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.ai.base import (
    AIProviderError,
)

from app.services.ai.storybook_base import (
    StorybookAIProvider,
)

from app.services.storybook_knowledge import (
    InsufficientKnowledgeError,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.services.storybook_generation import (
    StorybookGenerationResult,
    StorybookKnowledgeChangedError,
    generate_storybook_candidate,
)

from app.services import storybook_generation


class TestStorybookGenerationPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe integration database."
            )

        print(
            "\nStorybook generation integration database:",
            database_name,
        )

    def setUp(self):

        self.now = datetime.now(timezone.utc)

        self.reviewer_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.fact_ids = [
            uuid.uuid4()
            for _ in range(4)
        ]

        self.source_url = (
            "https://example.com/test-source"
        )

        self.addCleanup(
            self.cleanup_records
        )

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

        # Allow the simulated source URL only
        # during this integration test.

        patcher = patch(

            "app.services.fact_review.validate_source_url",

            side_effect=lambda url: (
                url == self.source_url
            ),
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        self.create_test_records()

        self.provider = MagicMock(
            spec=StorybookAIProvider,
        )

        self.provider.generate_storybook.side_effect = (
            self.build_candidate
        )

    def create_test_records(self):

        reviewer = Parent(

            id=self.reviewer_id,

            email=(
                f"test-reviewer-{self.reviewer_id}"
                "@example.com"
            ),

            password_hash="test-only-unused-password-hash",

            is_verified=True,
        )

        destination = Destination(

            id=self.destination_id,

            name=f"Test Rajasthan {self.destination_id}",

            slug=f"test-rajasthan-{self.destination_id}",

            destination_type="state",

            is_active=True,

            is_playable=True,
        )

        category = LearningCategory(

            id=self.category_id,

            name=f"Test Geography {self.category_id}",

            slug=f"test-geography-{self.category_id}",

            description="Simulated geography category.",

            icon="map",
        )

        self.db.add_all([
            reviewer,
            destination,
            category,
        ])

        self.db.flush()

        source = KnowledgeSource(

            id=self.source_id,

            publisher="Simulated Test Publisher",

            source_title="Simulated Geography Source",

            source_url=self.source_url,

            verification_status="approved",

            license_name="Simulated test licence",

            license_info="Simulated usage permission.",

            policy_url="https://example.com/policy",

            automated_retrieval_allowed=True,

            ai_processing_allowed=True,

            evidence_storage_allowed=True,

            educational_adaptation_allowed=True,

            commercial_use_allowed=True,

            attribution_required=True,

            attribution_text="Credit: Simulated Publisher",

            permission_reviewed_at=self.now,

            permission_expires_at=(
                self.now + timedelta(days=30)
            ),

            robots_allowed=True,

            robots_checked_at=self.now,

            reviewed_by=self.reviewer_id,

            reviewed_at=self.now,

            review_notes="Simulated source approval.",
        )

        self.db.add(source)

        self.db.flush()

        simulated_facts = [

            "Rajasthan is a state in northwestern India.",

            "Jaipur is the capital of Rajasthan.",

            "The Thar Desert covers a large part "
            "of western Rajasthan.",

            "The Aravalli Range extends across Rajasthan.",
        ]

        for fact_id, fact_text in zip(
            self.fact_ids,
            simulated_facts,
        ):

            fact = KnowledgeFact(

                id=fact_id,

                destination_id=self.destination_id,

                category_id=self.category_id,

                knowledge_source_id=self.source_id,

                fact_text=fact_text,

                evidence_excerpt=fact_text,

                source_locator=self.source_url,

                review_status="approved",

                reviewed_at=self.now,

                reviewed_by=self.reviewer_id,

                review_notes="Simulated verified fact.",
            )

            self.db.add(fact)

        # Committed fixtures are required so that
        # separate sessions can modify these records.

        self.db.commit()

    def cleanup_records(self):

        if verify_test_database() != "explore_india_test":

            raise RuntimeError(
                "Unsafe cleanup database."
            )

        with TestSessionLocal() as db:

            actual_database = db.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != "explore_india_test":

                raise RuntimeError(
                    "Unexpected cleanup database."
                )

            # Delete only records owned by this test.

            db.execute(
                delete(KnowledgeFact).where(

                    KnowledgeFact.knowledge_source_id
                    == self.source_id
                )
            )

            db.execute(
                delete(KnowledgeSource).where(

                    KnowledgeSource.id
                    == self.source_id
                )
            )

            db.execute(
                delete(Storybook).where(

                    Storybook.destination_id
                    == self.destination_id
                )
            )

            db.execute(
                delete(Destination).where(

                    Destination.id
                    == self.destination_id
                )
            )

            db.execute(
                delete(LearningCategory).where(

                    LearningCategory.id
                    == self.category_id
                )
            )

            db.execute(
                delete(Parent).where(

                    Parent.id
                    == self.reviewer_id
                )
            )

            db.commit()

    # ------------------------------------
    # Simulated AI response
    # ------------------------------------

    def build_candidate(self, selection):

        pages = []

        for page_number, fact in enumerate(

            selection.facts,

            start=1,
        ):

            pages.append({

                "page_number": page_number,

                "page_text": (
                    f"Look, little explorer! "
                    f"{fact.fact_text}"
                ),

                "illustration_prompt": (
                    "A friendly fictional magical train."
                ),

                "alt_text": (
                    "A cheerful magical train."
                ),

                "fact_ids": [
                    str(fact.fact_id),
                ],
            })

        first_fact = selection.facts[0]

        payload = {

            "title": "Our Magical Rajasthan Adventure",

            "description": (
                "A simulated educational journey."
            ),

            "pages": pages,

            "activities": [
                {
                    "sequence": 1,

                    "page_number": 1,

                    "activity_type": "multiple_choice",

                    "question": (
                        "Which fact did we just learn?"
                    ),

                    "options": [
                        first_fact.fact_text,

                        "We have not learned anything.",
                    ],

                    "correct_option_index": 0,

                    "explanation": first_fact.fact_text,

                    "fact_ids": [
                        str(first_fact.fact_id),
                    ],
                }
            ],
        }

        return (
            StorybookGenerationResponse.model_validate(
                payload
            )
        )

    def generate(self):

        return generate_storybook_candidate(

            db=self.db,

            provider=self.provider,

            destination_id=self.destination_id,

            category_id=self.category_id,

            age_band="4-6",

            language_code="en",
        )

    # ------------------------------------
    # Independent database updates
    # ------------------------------------

    def update_record(
        self,
        model,
        record_id,
        **changes,
    ):

        with TestSessionLocal() as db:

            record = db.get(
                model,
                record_id,
            )

            for field, value in changes.items():

                setattr(
                    record,
                    field,
                    value,
                )

            db.commit()

    def change_source(self, **changes):

        self.update_record(

            KnowledgeSource,

            self.source_id,

            **changes,
        )

    def change_fact(self, **changes):

        self.update_record(

            KnowledgeFact,

            self.fact_ids[0],

            **changes,
        )

    def candidate_with_source_change(
        self,
        **changes,
    ):

        def simulate_generation(selection):

            self.change_source(**changes)

            return self.build_candidate(
                selection
            )

        return simulate_generation

    # ------------------------------------
    # Successful generation
    # ------------------------------------

    def test_successful_generation(self):

        result = self.generate()

        self.assertIsInstance(
            result,
            StorybookGenerationResult,
        )

        self.assertEqual(
            result.status,
            "validated_candidate",
        )

        self.assertTrue(
            result.requires_human_review
        )

        self.assertTrue(
            result.validation_report.is_valid
        )

        self.assertEqual(
            len(result.candidate.pages),
            4,
        )

        self.provider.generate_storybook.assert_called_once()

    def test_no_open_transaction_during_ai_request(self):

        def simulate_generation(selection):

            self.assertFalse(
                self.db.in_transaction()
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        self.generate()

        self.assertFalse(
            self.db.in_transaction()
        )

    def test_generation_does_not_persist_storybooks(self):

        with patch.object(

            self.db,

            "commit",

            wraps=self.db.commit,

        ) as commit:

            self.generate()

            commit.assert_not_called()

        with TestSessionLocal() as verification_db:

            count = verification_db.execute(

                select(func.count(Storybook.id))

                .where(
                    Storybook.destination_id
                    == self.destination_id
                )

            ).scalar_one()

            self.assertEqual(count, 0)

    # ------------------------------------
    # Pre-generation protection
    # ------------------------------------

    def test_pending_source_blocks_generation(self):

        self.change_source(
            verification_status="pending"
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.generate()

        self.provider.generate_storybook.assert_not_called()

    def test_permission_change_before_ai_request(self):

        original_select = (
            storybook_generation
            .select_storybook_knowledge
        )

        def select_then_revoke(*args, **kwargs):

            selection = original_select(
                *args,
                **kwargs,
            )

            self.change_source(
                ai_processing_allowed=False,
            )

            return selection

        with patch(

            "app.services.storybook_generation."
            "select_storybook_knowledge",

            side_effect=select_then_revoke,

        ):

            with self.assertRaises(
                StorybookKnowledgeChangedError
            ):

                self.generate()

        self.provider.generate_storybook.assert_not_called()

    # ------------------------------------
    # Provider and candidate failures
    # ------------------------------------

    def test_provider_failure_propagated(self):

        self.provider.generate_storybook.side_effect = (
            AIProviderError(
                "Simulated AI request failure."
            )
        )

        with self.assertRaises(AIProviderError):

            self.generate()

        self.assertFalse(
            self.db.in_transaction()
        )

    def test_invalid_candidate_rejected(self):

        def invalid_generation(selection):

            candidate = self.build_candidate(
                selection
            )

            candidate.pages[0].page_text = (
                " ".join(["word"] * 31)
            )

            return candidate

        self.provider.generate_storybook.side_effect = (
            invalid_generation
        )

        with self.assertRaises(
            StorybookValidationError
        ):

            self.generate()

    # ------------------------------------
    # Permission changes during generation
    # ------------------------------------

    def test_source_revoked_during_generation(self):

        self.provider.generate_storybook.side_effect = (
            self.candidate_with_source_change(

                verification_status="rejected",
            )
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_usage_permission_denied_during_generation(self):

        self.provider.generate_storybook.side_effect = (
            self.candidate_with_source_change(

                educational_adaptation_allowed=False,
            )
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_permission_expires_during_generation(self):

        self.provider.generate_storybook.side_effect = (
            self.candidate_with_source_change(

                permission_expires_at=(
                    self.now - timedelta(seconds=1)
                ),
            )
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    # ------------------------------------
    # Fact changes during generation
    # ------------------------------------

    def test_fact_rejected_during_generation(self):

        def simulate_generation(selection):

            self.change_fact(
                review_status="rejected",
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_fact_text_modified_during_generation(self):

        def simulate_generation(selection):

            self.change_fact(
                fact_text="Modified simulated knowledge fact.",
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_evidence_modified_during_generation(self):

        def simulate_generation(selection):

            self.change_fact(
                evidence_excerpt="Modified supporting evidence.",
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_fact_deleted_during_generation(self):

        def simulate_generation(selection):

            with TestSessionLocal() as db:

                db.execute(
                    delete(KnowledgeFact).where(

                        KnowledgeFact.id
                        == self.fact_ids[0]
                    )
                )

                db.commit()

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    # ------------------------------------
    # Metadata and context changes
    # ------------------------------------

    def test_attribution_changed_during_generation(self):

        self.provider.generate_storybook.side_effect = (
            self.candidate_with_source_change(

                attribution_text=(
                    "Updated attribution requirements."
                ),
            )
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_destination_disabled_during_generation(self):

        def simulate_generation(selection):

            self.update_record(

                Destination,

                self.destination_id,

                is_active=False,
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()

    def test_category_changed_during_generation(self):

        def simulate_generation(selection):

            self.update_record(

                LearningCategory,

                self.category_id,

                name=f"Updated Category {self.category_id}",
            )

            return self.build_candidate(
                selection
            )

        self.provider.generate_storybook.side_effect = (
            simulate_generation
        )

        with self.assertRaises(
            StorybookKnowledgeChangedError
        ):

            self.generate()


if __name__ == "__main__":

    unittest.main(verbosity=2)