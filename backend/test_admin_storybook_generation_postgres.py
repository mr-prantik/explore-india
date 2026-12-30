import unittest
import uuid

from unittest.mock import Mock, patch

from sqlalchemy import (
    func,
    select,
    update,
)

import test_storybook_lifecycle_postgres as lifecycle_tests

from app.models import (
    Parent,
    Storybook,
    StoryVersion,
    KnowledgeSource,
    KnowledgeFact,
)

from app.schemas.admin_storybook import (
    StorybookGenerationResponse,
)

from app.services import (
    admin_storybook_generation as orchestration,
)

from app.services.admin_storybook_generation import (
    generate_admin_storybook,
)

from app.services.storybook_lifecycle import (
    StorybookAdministratorError,
)

from app.services.storybook_query import (
    get_storybook_version_detail,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.services.storybook_generation import (
    StorybookKnowledgeChangedError,
)

MODULE = (
    "app.services.admin_storybook_generation"
)


class TestAdminStorybookGenerationPostgres(
    lifecycle_tests.TestStorybookLifecyclePostgres
):

    # ==================================================
    # INTEGRATION TEST HELPERS
    # ==================================================

    def prepare_provider(self):
        """
        Reuse the existing generation test fixture.

        This preflight operation uses the simulated
        provider and produces a validated candidate
        without persisting a storybook.

        Reset recorded mock calls while preserving
        the provider's configured return values.
        """

        generation = self.generate()

        if isinstance(self.provider, Mock):

            self.provider.reset_mock()

        return generation

    def generate_admin_draft(
        self,
        **changes,
    ):

        arguments = {
            "db": self.db,

            "provider": self.provider,

            "administrator_id": (
                self.administrator_id
            ),

            "destination_id": (
                self.destination_id
            ),

            "category_id": self.category_id,

            "age_band": "4-6",

            "language_code": "en",
        }

        arguments.update(changes)

        return generate_admin_storybook(
            **arguments
        )

    def count_fixture_storybooks(self):

        with TestSessionLocal() as verification_db:

            return verification_db.execute(
                select(
                    func.count(Storybook.id)
                )
                .where(
                    Storybook.destination_id
                    == self.destination_id,

                    Storybook.category_id
                    == self.category_id,
                )
            ).scalar_one()

    def count_fixture_versions(self):

        with TestSessionLocal() as verification_db:

            return verification_db.execute(
                select(
                    func.count(StoryVersion.id)
                )
                .join(
                    Storybook,

                    StoryVersion.storybook_id
                    == Storybook.id,
                )
                .where(
                    Storybook.destination_id
                    == self.destination_id,

                    Storybook.category_id
                    == self.category_id,
                )
            ).scalar_one()

    def get_generated_version_id(
        self,
        result,
    ):

        return uuid.UUID(
            str(result["story_version_id"])
        )

    def update_knowledge_source(
        self,
        source_id,
        **changes,
    ):

        with TestSessionLocal() as modification_db:

            modification_db.execute(
                update(KnowledgeSource)
                .where(
                    KnowledgeSource.id
                    == source_id
                )
                .values(**changes)
            )

            modification_db.commit()

    def update_knowledge_fact(
        self,
        fact_id,
        **changes,
    ):

        with TestSessionLocal() as modification_db:

            modification_db.execute(
                update(KnowledgeFact)
                .where(
                    KnowledgeFact.id
                    == fact_id
                )
                .values(**changes)
            )

            modification_db.commit()

    # ==================================================
    # SUCCESSFUL GENERATION
    # ==================================================

    def test_admin_generation_actual_draft_persistence(
        self,
    ):

        self.prepare_provider()

        result = self.generate_admin_draft()

        version_id = (
            self.get_generated_version_id(
                result
            )
        )

        with TestSessionLocal() as verification_db:

            version = verification_db.get(
                StoryVersion,
                version_id,
            )

            self.assertIsNotNone(version)

            self.assertEqual(
                version.status,
                "draft",
            )

            self.assertIsNotNone(
                version.generated_at
            )

            self.assertEqual(
                version.age_band,
                "4-6",
            )

            self.assertEqual(
                version.language_code,
                "en",
            )

        self.assertTrue(
            result["requires_human_review"]
        )

        self.assertEqual(
            self.count_fixture_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            1,
        )

    def test_admin_generation_response_compatibility(
        self,
    ):

        self.prepare_provider()

        result = self.generate_admin_draft()

        response = (
            StorybookGenerationResponse
            .model_validate(result)
        )

        self.assertEqual(
            response.destination_id,
            self.destination_id,
        )

        self.assertEqual(
            response.category_id,
            self.category_id,
        )

        self.assertEqual(
            response.status,
            "draft",
        )

        self.assertGreater(
            response.page_count,
            0,
        )

        self.assertGreater(
            response.activity_count,
            0,
        )

    def test_admin_generation_persisted_fact_traceability(
        self,
    ):

        self.prepare_provider()

        result = self.generate_admin_draft()

        version_id = (
            self.get_generated_version_id(
                result
            )
        )

        detail = get_storybook_version_detail(
            db=self.db,
            story_version_id=version_id,
        )

        reference_count = 0

        for page in detail["pages"]:

            self.assertGreater(
                len(page["fact_references"]),
                0,
            )

            for reference in page[
                "fact_references"
            ]:

                self.assertEqual(
                    reference["story_page_id"],
                    page["id"],
                )

                self.assertEqual(
                    reference["fact"][
                        "review_status"
                    ],
                    "approved",
                )

                self.assertTrue(
                    reference["fact"][
                        "evidence_excerpt"
                    ]
                )

                reference_count += 1

        for activity in detail[
            "activities"
        ]:

            for reference in activity[
                "fact_references"
            ]:

                self.assertEqual(
                    reference["story_activity_id"],
                    activity["id"],
                )

                reference_count += 1

        self.assertEqual(
            reference_count,

            result["fact_reference_count"],
        )

    def test_admin_generation_source_attribution_persisted(
        self,
    ):

        self.prepare_provider()

        result = self.generate_admin_draft()

        version_id = (
            self.get_generated_version_id(
                result
            )
        )

        detail = get_storybook_version_detail(
            db=self.db,
            story_version_id=version_id,
        )

        self.assertGreater(
            len(detail["source_references"]),
            0,
        )

        source_reference_count = len(
            detail["source_references"]
        )

        for reference in detail[
            "source_references"
        ]:

            self.assertTrue(
                reference["publisher_snapshot"]
            )

            self.assertTrue(
                reference["source_url_snapshot"]
            )

            self.assertTrue(
                reference["license_name_snapshot"]
            )

            self.assertIsNotNone(
                reference[
                    "permission_reviewed_at_snapshot"
                ]
            )

        for page in detail["pages"]:

            source_reference_count += len(
                page["source_references"]
            )

        self.assertEqual(
            source_reference_count,

            result["source_reference_count"],
        )

    # ==================================================
    # VERSION MANAGEMENT
    # ==================================================

    def test_admin_generation_multiple_versions(self):

        self.prepare_provider()

        first = self.generate_admin_draft()

        second = self.generate_admin_draft()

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
            self.count_fixture_storybooks(),
            1,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            2,
        )

    def test_admin_generation_does_not_approve_or_publish(
        self,
    ):

        self.prepare_provider()

        result = self.generate_admin_draft()

        version_id = (
            self.get_generated_version_id(
                result
            )
        )

        version = self.get_version(
            version_id
        )

        self.assertEqual(
            version.status,
            "draft",
        )

        self.assertIsNone(
            version.submitted_at
        )

        self.assertIsNone(
            version.reviewed_by
        )

        self.assertIsNone(
            version.reviewed_at
        )

        self.assertIsNone(
            version.approved_content_fingerprint
        )

        self.assertIsNone(
            version.published_by
        )

        self.assertIsNone(
            version.published_at
        )

    def test_admin_generation_preserves_existing_publication(
        self,
    ):

        published_id = (
            self.create_published_version()
        )

        self.prepare_provider()

        result = self.generate_admin_draft()

        generated_id = (
            self.get_generated_version_id(
                result
            )
        )

        published = self.get_version(
            published_id
        )

        generated = self.get_version(
            generated_id
        )

        self.assertEqual(
            published.status,
            "published",
        )

        self.assertEqual(
            generated.status,
            "draft",
        )

        self.assertEqual(
            published.storybook_id,
            generated.storybook_id,
        )

        self.assertIsNone(
            published.withdrawn_at
        )

        storybook = self.get_storybook(
            published.storybook_id
        )

        self.assertEqual(
            storybook.status,
            "published",
        )

    # ==================================================
    # ADMINISTRATOR AUTHORIZATION
    # ==================================================

    def test_admin_generation_nonexistent_administrator(
        self,
    ):

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate_admin_draft(
                administrator_id=uuid.uuid4(),
            )

        self.assertEqual(
            self.count_fixture_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_revoked_admin_allowlist(
        self,
    ):

        self.mock_lifecycle_settings.ADMIN_EMAILS = (
            "another-admin@example.com"
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_unverified_administrator(
        self,
    ):

        self.db.execute(
            update(Parent)
            .where(
                Parent.id
                == self.administrator_id
            )
            .values(
                is_verified=False
            )
        )

        self.db.commit()

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_admin_revoked_after_ai(
        self,
    ):

        self.prepare_provider()

        real_generation = (
            orchestration
            .generate_storybook_candidate
        )

        def generate_then_revoke_admin(
            **kwargs,
        ):

            candidate = real_generation(
                **kwargs
            )

            # Simulate administrator access being
            # revoked after the external AI operation
            # but before persistence.

            self.mock_lifecycle_settings.ADMIN_EMAILS = (
                "another-admin@example.com"
            )

            return candidate

        with patch(
            f"{MODULE}.generate_storybook_candidate",

            side_effect=generate_then_revoke_admin,
        ):

            with self.assertRaises(
                StorybookAdministratorError
            ):

                self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    # ==================================================
    # KNOWLEDGE PERMISSION FAILURES
    # ==================================================

    def test_admin_generation_revoked_source_blocks_generation(
        self,
    ):

        generation = self.prepare_provider()

        source_ids = {
            fact.source_id
            for fact in generation.selection.facts
        }

        for source_id in source_ids:

            self.update_knowledge_source(
                source_id,

                verification_status="rejected",
            )

        with self.assertRaises(ValueError):

            self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_source_revoked_before_persistence(
        self,
    ):

        self.prepare_provider()

        real_generation = (
            orchestration
            .generate_storybook_candidate
        )

        def generate_then_revoke_source(
            **kwargs,
        ):

            candidate = real_generation(
                **kwargs
            )

            source_id = (
                candidate.selection.facts[0]
                .source_id
            )

            self.update_knowledge_source(
                source_id,

                commercial_use_allowed=False,
            )

            return candidate

        with patch(
            f"{MODULE}.generate_storybook_candidate",

            side_effect=generate_then_revoke_source,
        ):

            with self.assertRaises(
                StorybookKnowledgeChangedError
            ):

                self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_fact_revoked_before_persistence(
        self,
    ):

        self.prepare_provider()

        real_generation = (
            orchestration
            .generate_storybook_candidate
        )

        def generate_then_revoke_fact(
            **kwargs,
        ):

            candidate = real_generation(
                **kwargs
            )

            fact_id = (
                candidate.selection.facts[0]
                .fact_id
            )

            self.update_knowledge_fact(
                fact_id,

                review_status="rejected",
            )

            return candidate

        with patch(
            f"{MODULE}.generate_storybook_candidate",

            side_effect=generate_then_revoke_fact,
        ):

            with self.assertRaises(
                StorybookKnowledgeChangedError
            ):

                self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    # ==================================================
    # FAILURE AND TRANSACTION ROLLBACK
    # ==================================================

    def test_admin_generation_persistence_failure(
        self,
    ):

        self.prepare_provider()

        with patch(
            f"{MODULE}.persist_storybook",

            side_effect=RuntimeError(
                "Simulated persistence failure."
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.generate_admin_draft()

        self.assertEqual(
            self.count_fixture_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )

    def test_admin_generation_failed_commit_rolls_back(
        self,
    ):

        self.prepare_provider()

        # Real generation and persistence are executed,
        # but the final database commit is interrupted.

        with patch.object(
            self.db,

            "commit",

            side_effect=RuntimeError(
                "Simulated database commit failure."
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.generate_admin_draft()

        # Use an independent database session to
        # verify that no partial draft was committed.

        self.assertEqual(
            self.count_fixture_storybooks(),
            0,
        )

        self.assertEqual(
            self.count_fixture_versions(),
            0,
        )


if __name__ == "__main__":

    print(
        "\nAdministrator storybook generation database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)