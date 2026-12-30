import unittest
import uuid

from types import SimpleNamespace
from unittest.mock import (
    MagicMock,
    call,
    patch,
)

from pydantic import ValidationError

from app.schemas.admin_storybook import (
    StorybookGenerationResponse,
)

from app.services.ai.base import (
    AIProviderError,
)

from app.services.storybook_lifecycle import (
    StorybookAdministratorError,
)

from app.services.source_permissions import (
    SourcePermissionError,
)

from app.services.admin_storybook_generation import (
    generate_admin_storybook,
)


MODULE = (
    "app.services.admin_storybook_generation"
)


class TestAdminStorybookGeneration(
    unittest.TestCase
):

    def setUp(self):

        self.db = MagicMock()

        self.provider = MagicMock()

        self.administrator_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()

        self.story_version_id = uuid.uuid4()

        self.administrator = SimpleNamespace(
            id=self.administrator_id,
            email="admin@example.com",
            is_verified=True,
        )

        self.generation = SimpleNamespace(
            status="validated_candidate",
            requires_human_review=True,
        )

        self.persistence_result = {
            "storybook_id": str(
                self.storybook_id
            ),

            "story_version_id": str(
                self.story_version_id
            ),

            "destination_id": str(
                self.destination_id
            ),

            "destination": "Rajasthan",

            "category_id": str(
                self.category_id
            ),

            "category": "Geography",

            "title": (
                "A Magical Trip to Rajasthan"
            ),

            "age_band": "4-6",

            "language_code": "en",

            "version_number": 1,

            "status": "draft",

            "page_count": 4,

            "activity_count": 2,

            "fact_reference_count": 6,

            "source_reference_count": 5,

            "distinct_source_count": 1,

            "requires_human_review": True,
        }

        # ------------------------------------------------
        # Mock administrator authorization
        # ------------------------------------------------

        self.admin_patch = patch(
            f"{MODULE}.require_administrator",

            return_value=self.administrator,
        )

        self.mock_admin = (
            self.admin_patch.start()
        )

        self.addCleanup(
            self.admin_patch.stop
        )

        # ------------------------------------------------
        # Mock storybook generation
        # ------------------------------------------------

        self.generation_patch = patch(
            f"{MODULE}.generate_storybook_candidate",

            return_value=self.generation,
        )

        self.mock_generation = (
            self.generation_patch.start()
        )

        self.addCleanup(
            self.generation_patch.stop
        )

        # ------------------------------------------------
        # Mock draft persistence
        # ------------------------------------------------

        self.persistence_patch = patch(
            f"{MODULE}.persist_storybook",

            return_value=self.persistence_result,
        )

        self.mock_persistence = (
            self.persistence_patch.start()
        )

        self.addCleanup(
            self.persistence_patch.stop
        )

    # ==================================================
    # TEST HELPER
    # ==================================================

    def generate(self, **changes):

        arguments = {
            "db": self.db,

            "provider": self.provider,

            "administrator_id": (
                self.administrator_id
            ),

            "destination_id": self.destination_id,

            "category_id": self.category_id,

            "age_band": "4-6",

            "language_code": "en",
        }

        arguments.update(changes)

        return generate_admin_storybook(
            **arguments
        )

    # ==================================================
    # SUCCESSFUL GENERATION
    # ==================================================

    def test_successful_generation(self):

        result = self.generate()

        self.assertEqual(
            result["status"],
            "draft",
        )

        self.assertEqual(
            result["storybook_id"],
            str(self.storybook_id),
        )

        self.assertEqual(
            result["story_version_id"],
            str(self.story_version_id),
        )

        self.assertTrue(
            result["requires_human_review"]
        )

        self.mock_generation.assert_called_once()

        self.mock_persistence.assert_called_once()

    def test_generation_response_schema_compatible(
        self,
    ):

        result = self.generate()

        response = (
            StorybookGenerationResponse
            .model_validate(result)
        )

        self.assertEqual(
            response.storybook_id,
            self.storybook_id,
        )

        self.assertEqual(
            response.story_version_id,
            self.story_version_id,
        )

        self.assertEqual(
            response.status,
            "draft",
        )

    def test_correct_generation_context(self):

        self.generate()

        self.mock_generation.assert_called_once_with(
            db=self.db,

            provider=self.provider,

            destination_id=self.destination_id,

            category_id=self.category_id,

            age_band="4-6",

            language_code="en",
        )

    def test_generated_candidate_passed_to_persistence(
        self,
    ):

        self.generate()

        self.mock_persistence.assert_called_once_with(
            db=self.db,

            generation=self.generation,
        )

    def test_default_language_is_english(self):

        generate_admin_storybook(
            db=self.db,

            provider=self.provider,

            administrator_id=self.administrator_id,

            destination_id=self.destination_id,

            category_id=self.category_id,

            age_band="4-6",
        )

        self.mock_generation.assert_called_once_with(
            db=self.db,

            provider=self.provider,

            destination_id=self.destination_id,

            category_id=self.category_id,

            age_band="4-6",

            language_code="en",
        )

    def test_all_supported_age_bands(self):

        for age_band in (
            "4-6",
            "7-8",
            "9-10",
        ):

            with self.subTest(
                age_band=age_band
            ):

                self.generate(
                    age_band=age_band
                )

                arguments = (
                    self.mock_generation
                    .call_args.kwargs
                )

                self.assertEqual(
                    arguments["age_band"],
                    age_band,
                )

        self.assertEqual(
            self.mock_generation.call_count,
            3,
        )

    # ==================================================
    # INVALID GENERATION REQUESTS
    # ==================================================

    def test_invalid_age_band(self):

        with self.assertRaises(
            ValidationError
        ):

            self.generate(
                age_band="11-14"
            )

        self.mock_admin.assert_not_called()

        self.mock_generation.assert_not_called()

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_unsupported_language(self):

        with self.assertRaises(
            ValidationError
        ):

            self.generate(
                language_code="hi"
            )

        self.mock_admin.assert_not_called()

        self.mock_generation.assert_not_called()

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_invalid_destination_id(self):

        with self.assertRaises(
            ValidationError
        ):

            self.generate(
                destination_id="invalid-uuid"
            )

        self.mock_admin.assert_not_called()

        self.mock_generation.assert_not_called()

        self.mock_persistence.assert_not_called()

    def test_invalid_category_id(self):

        with self.assertRaises(
            ValidationError
        ):

            self.generate(
                category_id="invalid-uuid"
            )

        self.mock_admin.assert_not_called()

        self.mock_generation.assert_not_called()

        self.mock_persistence.assert_not_called()

    # ==================================================
    # ADMINISTRATOR AUTHORIZATION
    # ==================================================

    def test_administrator_authorized_twice(self):

        self.generate()

        self.assertEqual(
            self.mock_admin.call_count,
            2,
        )

        expected_calls = [
            call(
                db=self.db,

                administrator_id=(
                    self.administrator_id
                ),
            ),

            call(
                db=self.db,

                administrator_id=(
                    self.administrator_id
                ),
            ),
        ]

        self.assertEqual(
            self.mock_admin.call_args_list,
            expected_calls,
        )

    def test_initial_administrator_access_denied(self):

        self.mock_admin.side_effect = (
            StorybookAdministratorError(
                "Administrator access required."
            )
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate()

        self.mock_generation.assert_not_called()

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_administrator_revoked_during_generation(
        self,
    ):

        self.mock_admin.side_effect = [
            self.administrator,

            StorybookAdministratorError(
                "Administrator access revoked."
            ),
        ]

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.generate()

        self.mock_generation.assert_called_once()

        self.assertEqual(
            self.mock_admin.call_count,
            2,
        )

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    # ==================================================
    # GENERATION FAILURE HANDLING
    # ==================================================

    def test_ai_provider_failure(self):

        self.mock_generation.side_effect = (
            AIProviderError(
                "Simulated AI request failure."
            )
        )

        with self.assertRaises(
            AIProviderError
        ):

            self.generate()

        self.mock_generation.assert_called_once()

        self.mock_persistence.assert_not_called()

        self.assertEqual(
            self.mock_admin.call_count,
            1,
        )

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    def test_no_eligible_knowledge_prevents_persistence(
        self,
    ):

        self.mock_generation.side_effect = (
            ValueError(
                "No eligible knowledge facts available."
            )
        )

        with self.assertRaises(ValueError):

            self.generate()

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    def test_candidate_validation_failure(self):

        self.mock_generation.side_effect = (
            ValueError(
                "Storybook candidate failed validation."
            )
        )

        with self.assertRaises(ValueError):

            self.generate()

        self.mock_persistence.assert_not_called()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    # ==================================================
    # PERSISTENCE FAILURE HANDLING
    # ==================================================

    def test_source_permission_failure_during_persistence(
        self,
    ):

        self.mock_persistence.side_effect = (
            SourcePermissionError(
                "Source usage permission revoked."
            )
        )

        with self.assertRaises(
            SourcePermissionError
        ):

            self.generate()

        self.mock_generation.assert_called_once()

        self.mock_persistence.assert_called_once()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    def test_persistence_failure_rolls_back(self):

        self.mock_persistence.side_effect = (
            RuntimeError(
                "Simulated database failure."
            )
        )

        with self.assertRaises(RuntimeError):

            self.generate()

        self.mock_generation.assert_called_once()

        self.mock_persistence.assert_called_once()

        self.db.commit.assert_not_called()

        self.assertEqual(
            self.db.rollback.call_count,
            2,
        )

    # ==================================================
    # OPERATION ORDER AND TRANSACTION OWNERSHIP
    # ==================================================

    def test_correct_orchestration_execution_order(
        self,
    ):

        tracker = MagicMock()

        tracker.attach_mock(
            self.mock_admin,
            "authorize",
        )

        tracker.attach_mock(
            self.db.rollback,
            "rollback",
        )

        tracker.attach_mock(
            self.mock_generation,
            "generate",
        )

        tracker.attach_mock(
            self.mock_persistence,
            "persist",
        )

        self.generate()

        self.assertEqual(
            tracker.mock_calls,
            [
                call.authorize(
                    db=self.db,

                    administrator_id=(
                        self.administrator_id
                    ),
                ),

                call.rollback(),

                call.generate(
                    db=self.db,

                    provider=self.provider,

                    destination_id=(
                        self.destination_id
                    ),

                    category_id=(
                        self.category_id
                    ),

                    age_band="4-6",

                    language_code="en",
                ),

                call.authorize(
                    db=self.db,

                    administrator_id=(
                        self.administrator_id
                    ),
                ),

                call.persist(
                    db=self.db,

                    generation=self.generation,
                ),
            ],
        )

    def test_authorization_transaction_ends_before_ai(
        self,
    ):

        def generate_candidate(**kwargs):

            self.db.rollback.assert_called_once()

            return self.generation

        self.mock_generation.side_effect = (
            generate_candidate
        )

        self.generate()

    def test_orchestration_does_not_commit_directly(
        self,
    ):

        self.generate()

        self.db.commit.assert_not_called()

        self.mock_persistence.assert_called_once()

    def test_orchestration_does_not_write_directly(
        self,
    ):

        self.generate()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.flush.assert_not_called()

        self.db.execute.assert_not_called()

    # ==================================================
    # RESPONSE AND RESOURCE OWNERSHIP
    # ==================================================

    def test_persistence_response_returned_unchanged(
        self,
    ):

        expected = (
            self.persistence_result.copy()
        )

        result = self.generate()

        self.assertEqual(
            result,
            expected,
        )

        self.assertIs(
            result,
            self.persistence_result,
        )

    def test_generation_returns_draft_only(self):

        result = self.generate()

        self.assertEqual(
            result["status"],
            "draft",
        )

        self.assertTrue(
            result["requires_human_review"]
        )

        self.assertNotIn(
            "published_at",
            result,
        )

        self.assertNotIn(
            "approved_content_fingerprint",
            result,
        )

    def test_provider_not_closed_by_orchestration(
        self,
    ):

        self.generate()

        self.provider.close.assert_not_called()

    def test_provider_not_closed_on_failure(self):

        self.mock_generation.side_effect = (
            AIProviderError(
                "Simulated provider failure."
            )
        )

        with self.assertRaises(
            AIProviderError
        ):

            self.generate()

        self.provider.close.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)