import unittest
import uuid

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import func, select, text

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
)

from app.services.storybook_config import (
    StorybookConfigurationError,
    get_age_band_config,
)

from app.services.storybook_knowledge import (
    StorybookKnowledgeError,
    InsufficientKnowledgeError,
    generate_fact_fingerprint,
    select_storybook_knowledge,
    build_ai_fact_context,
)


class TestStorybookKnowledgePostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe integration database."
            )

        print(
            "\nStorybook knowledge integration database:",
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

        self.now = datetime.now(timezone.utc)

        self.reviewer_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.other_destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.other_category_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.source_url = (
            "https://example.com/test-source"
        )

        # Permit the simulated URL only inside tests.
        # The actual permission validator is not mocked.

        patcher = patch(
            "app.services.fact_review.validate_source_url",

            side_effect=lambda url: (
                url == self.source_url
            ),
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        self.create_test_records()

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

        self.destination = Destination(
            id=self.destination_id,

            name=f"Test Destination {self.destination_id}",

            slug=f"test-destination-{self.destination_id}",

            destination_type="state",

            is_active=True,

            is_playable=True,
        )

        other_destination = Destination(
            id=self.other_destination_id,

            name=(
                f"Other Destination "
                f"{self.other_destination_id}"
            ),

            slug=(
                f"other-destination-"
                f"{self.other_destination_id}"
            ),

            destination_type="state",

            is_active=True,

            is_playable=True,
        )

        self.category = LearningCategory(
            id=self.category_id,

            name=f"Test Geography {self.category_id}",

            slug=f"test-geography-{self.category_id}",

            description="Simulated geography category.",

            icon="map",
        )

        other_category = LearningCategory(
            id=self.other_category_id,

            name=f"Test Food {self.other_category_id}",

            slug=f"test-food-{self.other_category_id}",

            description="Simulated food category.",

            icon="food",
        )

        self.db.add_all([
            reviewer,
            self.destination,
            other_destination,
            self.category,
            other_category,
        ])

        self.db.flush()

        self.source = KnowledgeSource(
            id=self.source_id,

            publisher="Simulated Test Publisher",

            source_title="Simulated Test Source",

            source_url=self.source_url,

            verification_status="approved",

            license_name="Simulated test licence",

            license_info="Simulated test permission.",

            policy_url="https://example.com/policy",

            automated_retrieval_allowed=True,

            ai_processing_allowed=True,

            evidence_storage_allowed=True,

            educational_adaptation_allowed=True,

            commercial_use_allowed=True,

            attribution_required=True,

            attribution_text="Credit: Simulated Test Publisher",

            permission_reviewed_at=self.now,

            permission_expires_at=(
                self.now + timedelta(days=30)
            ),

            robots_allowed=True,

            robots_checked_at=self.now,

            reviewed_by=self.reviewer_id,

            reviewed_at=self.now,

            review_notes="Simulated permission review.",
        )

        self.db.add(self.source)

        self.db.flush()

    def create_fact(self, **overrides):

        values = {

            "id": uuid.uuid4(),

            "destination_id": self.destination_id,

            "category_id": self.category_id,

            "knowledge_source_id": self.source_id,

            "fact_text": "Simulated approved educational fact.",

            "evidence_excerpt": (
                "Simulated supporting evidence."
            ),

            "source_locator": self.source_url,

            "review_status": "approved",

            "reviewed_by": self.reviewer_id,

            "reviewed_at": self.now,

            "review_notes": "Simulated verified fact review.",
        }

        values.update(overrides)

        fact = KnowledgeFact(**values)

        self.db.add(fact)

        self.db.flush()

        return fact

    def select_knowledge(self, **overrides):

        values = {

            "db": self.db,

            "destination_id": self.destination_id,

            "category_id": self.category_id,

            "age_band": "4-6",

            "language_code": "en",
        }

        values.update(overrides)

        return select_storybook_knowledge(
            **values
        )

    # ------------------------------------
    # Basic knowledge selection
    # ------------------------------------

    def test_valid_approved_fact_selected(self):

        fact = self.create_fact()

        result = self.select_knowledge()

        self.assertEqual(
            len(result.facts),
            1,
        )

        self.assertEqual(
            result.facts[0].fact_id,
            fact.id,
        )

        self.assertEqual(
            result.facts[0].fact_text,
            fact.fact_text,
        )

    def test_empty_knowledge_blocked(self):

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_pending_fact_excluded(self):

        self.create_fact(
            review_status="pending",
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_rejected_fact_excluded(self):

        self.create_fact(
            review_status="rejected",
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_other_destination_excluded(self):

        self.create_fact(
            destination_id=self.other_destination_id,
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_other_category_excluded(self):

        self.create_fact(
            category_id=self.other_category_id,
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_destination_and_category_context(self):

        self.create_fact()

        result = self.select_knowledge()

        self.assertEqual(
            result.destination_id,
            self.destination_id,
        )

        self.assertEqual(
            result.destination_name,
            self.destination.name,
        )

        self.assertEqual(
            result.category_id,
            self.category_id,
        )

        self.assertEqual(
            result.category_name,
            self.category.name,
        )

    def test_missing_destination_blocked(self):

        with self.assertRaises(
            StorybookKnowledgeError
        ):

            self.select_knowledge(
                destination_id=uuid.uuid4(),
            )

    def test_missing_category_blocked(self):

        with self.assertRaises(
            StorybookKnowledgeError
        ):

            self.select_knowledge(
                category_id=uuid.uuid4(),
            )

    def test_inactive_destination_blocked(self):

        self.destination.is_active = False

        self.db.flush()

        self.create_fact()

        with self.assertRaises(
            StorybookKnowledgeError
        ):

            self.select_knowledge()

    def test_coming_soon_destination_allowed(self):

        self.destination.is_playable = False

        self.db.flush()

        self.create_fact()

        result = self.select_knowledge()

        self.assertEqual(
            len(result.facts),
            1,
        )

    # ------------------------------------
    # Source permission enforcement
    # ------------------------------------

    def test_unapproved_source_excluded(self):

        self.create_fact()

        for status in ("pending", "rejected"):

            with self.subTest(status=status):

                self.source.verification_status = status

                self.db.flush()

                with self.assertRaises(
                    InsufficientKnowledgeError
                ):

                    self.select_knowledge()

    def test_denied_or_unknown_permissions_excluded(self):

        self.create_fact()

        permission_fields = (
            "automated_retrieval_allowed",
            "ai_processing_allowed",
            "evidence_storage_allowed",
            "educational_adaptation_allowed",
            "commercial_use_allowed",
        )

        for field in permission_fields:

            for value in (False, None):

                with self.subTest(
                    field=field,
                    value=value,
                ):

                    setattr(
                        self.source,
                        field,
                        value,
                    )

                    self.db.flush()

                    with self.assertRaises(
                        InsufficientKnowledgeError
                    ):

                        self.select_knowledge()

                    setattr(
                        self.source,
                        field,
                        True,
                    )

                    self.db.flush()

        self.assertEqual(
            len(self.select_knowledge().facts),
            1,
        )

    def test_expired_permissions_excluded(self):

        self.create_fact()

        self.source.permission_expires_at = (
            self.now - timedelta(seconds=1)
        )

        self.db.flush()

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_missing_attribution_excluded(self):

        self.create_fact()

        self.source.attribution_text = None

        self.db.flush()

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_robots_denial_excluded(self):

        self.create_fact()

        self.source.robots_allowed = False

        self.db.flush()

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_source_reference_mismatch_excluded(self):

        self.create_fact(
            source_locator=(
                "https://example.com/different-source"
            ),
        )

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

    def test_permission_restoration(self):

        self.create_fact()

        self.assertEqual(
            len(self.select_knowledge().facts),
            1,
        )

        self.source.commercial_use_allowed = False

        self.db.flush()

        with self.assertRaises(
            InsufficientKnowledgeError
        ):

            self.select_knowledge()

        self.source.commercial_use_allowed = True

        self.db.flush()

        self.assertEqual(
            len(self.select_knowledge().facts),
            1,
        )

    # ------------------------------------
    # Age-specific configuration
    # ------------------------------------

    def test_age_specific_fact_limits(self):

        for index in range(30):

            self.create_fact(
                fact_text=(
                    f"Simulated approved fact {index}."
                ),
            )

        for age_band in (
            "4-6",
            "7-8",
            "9-10",
        ):

            with self.subTest(age_band=age_band):

                config = get_age_band_config(age_band)

                result = self.select_knowledge(
                    age_band=age_band,
                )

                self.assertEqual(
                    len(result.facts),
                    config.max_context_facts,
                )

    def test_invalid_age_band_blocked(self):

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.select_knowledge(
                age_band="11-15",
            )

    def test_invalid_language_blocked(self):

        with self.assertRaises(
            StorybookConfigurationError
        ):

            self.select_knowledge(
                language_code="invalid",
            )

    # ------------------------------------
    # Duplicates and provenance
    # ------------------------------------

    def test_duplicate_fact_text_excluded(self):

        self.create_fact(
            fact_text="Simulated educational fact.",
        )

        self.create_fact(
            fact_text="  SIMULATED educational  fact. ",
        )

        result = self.select_knowledge()

        self.assertEqual(
            len(result.facts),
            1,
        )

    def test_source_provenance_preserved(self):

        fact = self.create_fact()

        selected = self.select_knowledge().facts[0]

        self.assertEqual(
            selected.source_id,
            self.source_id,
        )

        self.assertEqual(
            selected.source_url,
            self.source_url,
        )

        self.assertEqual(
            selected.publisher,
            self.source.publisher,
        )

        self.assertEqual(
            selected.fact_fingerprint,
            generate_fact_fingerprint(fact),
        )

    def test_attribution_preserved(self):

        self.create_fact()

        selected = self.select_knowledge().facts[0]

        self.assertTrue(
            selected.attribution_required
        )

        self.assertEqual(
            selected.attribution_text,
            self.source.attribution_text,
        )

    def test_fingerprint_detects_modified_fact(self):

        fact = self.create_fact()

        original = (
            self.select_knowledge()
            .facts[0]
            .fact_fingerprint
        )

        fact.fact_text = "Modified simulated fact."

        self.db.flush()

        updated = (
            self.select_knowledge()
            .facts[0]
            .fact_fingerprint
        )

        self.assertNotEqual(
            original,
            updated,
        )

    def test_ai_context_contains_only_required_fields(self):

        fact = self.create_fact()

        selection = self.select_knowledge()

        context = build_ai_fact_context(
            selection
        )

        self.assertEqual(
            context,
            [{
                "fact_id": str(fact.id),

                "fact_text": fact.fact_text,
            }],
        )

    def test_selection_does_not_commit_transaction(self):

        self.create_fact()

        with patch.object(
            self.db,
            "commit",
            wraps=self.db.commit,
        ) as commit:

            self.select_knowledge()

            commit.assert_not_called()

        self.db.rollback()

        with TestSessionLocal() as verification_db:

            count = verification_db.execute(
                select(func.count(KnowledgeFact.id))
                .where(
                    KnowledgeFact.knowledge_source_id
                    == self.source_id
                )
            ).scalar_one()

            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)