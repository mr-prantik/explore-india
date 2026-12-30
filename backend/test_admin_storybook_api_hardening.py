import unittest
import uuid

from unittest.mock import (
    MagicMock,
    patch,
)

import test_admin_storybook_api as api_tests

from app.main import app

from app.services.ai.base import (
    AIProviderError,
)

from app.services.storybook_generation import (
    StorybookKnowledgeChangedError,
)

from app.test_database import (
    verify_test_database,
)


BASE_PATH = "/api/admin/storybooks"

ROUTER_MODULE = "app.routers.admin_storybooks"


# ======================================================
# OPENAPI CONTRACT TESTS
# ======================================================


class TestAdminStorybookOpenAPI(
    unittest.TestCase
):

    def setUp(self):

        self.openapi = app.openapi()

        self.paths = self.openapi["paths"]

        self.schemas = (
            self.openapi["components"]
            ["schemas"]
        )

    def expected_endpoints(self):

        return {
            (
                "get",
                f"{BASE_PATH}/",
            ),

            (
                "post",
                f"{BASE_PATH}/generate",
            ),

            (
                "get",
                (
                    f"{BASE_PATH}/"
                    "{storybook_id}/versions"
                ),
            ),

            (
                "get",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}"
                ),
            ),

            (
                "get",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/readiness"
                ),
            ),

            (
                "get",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/integrity"
                ),
            ),

            (
                "post",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/submit"
                ),
            ),

            (
                "patch",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/review"
                ),
            ),

            (
                "post",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/publish"
                ),
            ),

            (
                "post",
                (
                    f"{BASE_PATH}/versions/"
                    "{version_id}/withdraw"
                ),
            ),
        }

    def test_all_ten_endpoints_registered(self):

        actual = {
            (method, path)

            for path, operations in (
                self.paths.items()
            )

            if path.startswith(
                BASE_PATH
            )

            for method in operations

            if method in {
                "get",
                "post",
                "patch",
                "put",
                "delete",
            }
        }

        self.assertEqual(
            actual,
            self.expected_endpoints(),
        )

    def test_all_endpoints_declare_bearer_security(
        self,
    ):

        security_schemes = (
            self.openapi["components"]
            ["securitySchemes"]
        )

        bearer_schemes = {
            name

            for name, definition in (
                security_schemes.items()
            )

            if (
                definition.get("type")
                == "http"

                and definition.get("scheme")
                == "bearer"
            )
        }

        self.assertGreater(
            len(bearer_schemes),
            0,
        )

        for method, path in (
            self.expected_endpoints()
        ):

            with self.subTest(
                method=method,

                path=path,
            ):

                operation = (
                    self.paths[path][method]
                )

                security = operation.get(
                    "security",
                    [],
                )

                self.assertTrue(security)

                # Every declared security alternative
                # must require a bearer scheme.

                self.assertTrue(
                    all(
                        bearer_schemes.intersection(
                            requirement.keys()
                        )

                        for requirement in security
                    )
                )

    def test_generation_request_protected_fields(
        self,
    ):

        schema = self.schemas[
            "StorybookGenerationRequest"
        ]

        self.assertEqual(
            set(schema["properties"]),
            {
                "destination_id",
                "category_id",
                "age_band",
                "language_code",
            },
        )

        self.assertFalse(
            schema["additionalProperties"]
        )

    def test_review_request_protected_fields(
        self,
    ):

        schema = self.schemas[
            "StorybookReviewRequest"
        ]

        self.assertEqual(
            set(schema["properties"]),
            {
                "decision",
                "review_notes",
            },
        )

        self.assertFalse(
            schema["additionalProperties"]
        )

    def test_withdrawal_request_protected_fields(
        self,
    ):

        schema = self.schemas[
            "StorybookWithdrawalRequest"
        ]

        self.assertEqual(
            set(schema["properties"]),
            {
                "withdrawal_reason",
            },
        )

        self.assertFalse(
            schema["additionalProperties"]
        )

    def test_generation_declares_http_201(self):

        operation = self.paths[
            f"{BASE_PATH}/generate"
        ]["post"]

        self.assertIn(
            "201",
            operation["responses"],
        )

    def test_lifecycle_response_schema_registered(
        self,
    ):

        schema = self.schemas[
            "StorybookLifecycleResponse"
        ]

        properties = schema[
            "properties"
        ]

        required_response_fields = {
            "storybook_id",

            "story_version_id",

            "operation",

            "previous_status",

            "status",

            "administrator_id",

            "performed_at",

            "replaced_version_id",
        }

        self.assertTrue(
            required_response_fields.issubset(
                properties.keys()
            )
        )


# ======================================================
# API HARDENING INTEGRATION TESTS
# ======================================================


class TestAdminStorybookAPIHardening(
    api_tests.TestAdminStorybookAPI
):

    # ==================================================
    # RESPONSE FIXTURE
    # ==================================================

    def simulated_generation_response(self):

        return {
            "storybook_id": str(
                uuid.uuid4()
            ),

            "story_version_id": str(
                uuid.uuid4()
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

    # ==================================================
    # AI PROVIDER RESOURCE MANAGEMENT
    # ==================================================

    def test_hardening_provider_closed_on_success(
        self,
    ):

        provider = MagicMock()

        self.mock_provider_factory.return_value = (
            provider
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            return_value=(
                self.simulated_generation_response()
            ),
        ) as mock_generation:

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            201,

            response.text,
        )

        provider.close.assert_called_once()

        mock_generation.assert_called_once()

    def test_hardening_provider_closed_on_ai_failure(
        self,
    ):

        provider = MagicMock()

        self.mock_provider_factory.return_value = (
            provider
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            side_effect=AIProviderError(
                "Simulated AI provider failure."
            ),
        ):

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            502,

            response.text,
        )

        provider.close.assert_called_once()

    def test_hardening_provider_closed_on_knowledge_conflict(
        self,
    ):

        provider = MagicMock()

        self.mock_provider_factory.return_value = (
            provider
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            side_effect=StorybookKnowledgeChangedError(
                "Supporting knowledge changed."
            ),
        ):

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            409,

            response.text,
        )

        provider.close.assert_called_once()

    def test_hardening_cleanup_failure_preserves_response(
        self,
    ):

        provider = MagicMock()

        provider.close.side_effect = RuntimeError(
            "Simulated provider cleanup failure."
        )

        self.mock_provider_factory.return_value = (
            provider
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            return_value=(
                self.simulated_generation_response()
            ),
        ):

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            201,

            response.text,
        )

        provider.close.assert_called_once()

    # ==================================================
    # ERROR CONFIDENTIALITY
    # ==================================================

    def test_hardening_ai_error_details_not_exposed(
        self,
    ):

        internal_message = (
            "internal-provider-diagnostic-12345"
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            side_effect=AIProviderError(
                internal_message
            ),
        ):

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            502,
        )

        self.assertNotIn(
            internal_message,

            response.text,
        )

    def test_hardening_unexpected_error_not_exposed(
        self,
    ):

        internal_message = (
            "internal-database-diagnostic-12345"
        )

        with patch(
            f"{ROUTER_MODULE}.generate_admin_storybook",

            side_effect=RuntimeError(
                internal_message
            ),
        ):

            response = self.admin_request(
                "POST",

                f"{BASE_PATH}/generate",

                payload=self.generation_payload(),
            )

        self.assertEqual(
            response.status_code,
            500,
        )

        self.assertNotIn(
            internal_message,

            response.text,
        )

    def test_hardening_provider_initialization_error_hidden(
        self,
    ):

        internal_message = (
            "internal-provider-configuration-12345"
        )

        self.mock_provider_factory.side_effect = (
            RuntimeError(
                internal_message
            )
        )

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=self.generation_payload(),
        )

        self.assertEqual(
            response.status_code,
            503,
        )

        self.assertNotIn(
            internal_message,

            response.text,
        )

    # ==================================================
    # AUTOMATIC VERSION REPLACEMENT
    # ==================================================

    def test_hardening_api_replaces_published_version(
        self,
    ):

        first_id = (
            self.create_published_version()
        )

        second_id = (
            self.create_approved_version()
        )

        response = self.admin_request(
            "POST",

            (
                f"{BASE_PATH}/versions/"
                f"{second_id}/publish"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,

            response.text,
        )

        result = response.json()

        self.assertEqual(
            result["status"],
            "published",
        )

        self.assertEqual(
            result["replaced_version_id"],
            str(first_id),
        )

        first = self.get_version(
            first_id
        )

        second = self.get_version(
            second_id
        )

        self.assertEqual(
            first.status,
            "withdrawn",
        )

        self.assertEqual(
            second.status,
            "published",
        )

        self.assertEqual(
            first.withdrawn_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            first.withdrawn_at
        )

    def test_hardening_invalid_replacement_preserves_publication(
        self,
    ):

        first_id = (
            self.create_published_version()
        )

        second_id = (
            self.create_approved_version()
        )

        # Revoke a required source permission
        # before attempting replacement publication.

        self.modify_source(
            second_id,

            commercial_use_allowed=False,
        )

        response = self.admin_request(
            "POST",

            (
                f"{BASE_PATH}/versions/"
                f"{second_id}/publish"
            ),
        )

        self.assertEqual(
            response.status_code,
            409,

            response.text,
        )

        first = self.get_version(
            first_id
        )

        second = self.get_version(
            second_id
        )

        self.assertEqual(
            first.status,
            "published",
        )

        self.assertIsNone(
            first.withdrawn_at
        )

        self.assertEqual(
            second.status,
            "approved",
        )

        self.assertIsNone(
            second.published_at
        )

    # ==================================================
    # DUPLICATE LIFECYCLE OPERATIONS
    # ==================================================

    def test_hardening_duplicate_submission_blocked(
        self,
    ):

        version_id = self.create_draft()

        path = (
            f"{BASE_PATH}/versions/"
            f"{version_id}/submit"
        )

        first_response = self.admin_request(
            "POST",

            path,
        )

        self.assertEqual(
            first_response.status_code,
            200,
        )

        second_response = self.admin_request(
            "POST",

            path,
        )

        self.assertEqual(
            second_response.status_code,
            409,
        )

    def test_hardening_duplicate_publication_blocked(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        version = self.get_version(
            version_id
        )

        original_timestamp = (
            version.published_at
        )

        response = self.admin_request(
            "POST",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/publish"
            ),
        )

        self.assertEqual(
            response.status_code,
            409,
        )

        version = self.get_version(
            version_id
        )

        self.assertEqual(
            version.published_at,
            original_timestamp,
        )

    def test_hardening_duplicate_withdrawal_blocked(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        path = (
            f"{BASE_PATH}/versions/"
            f"{version_id}/withdraw"
        )

        payload = {
            "withdrawal_reason": (
                "Withdrawn for administrator review."
            ),
        }

        first_response = self.admin_request(
            "POST",

            path,

            payload=payload,
        )

        self.assertEqual(
            first_response.status_code,
            200,
        )

        second_response = self.admin_request(
            "POST",

            path,

            payload=payload,
        )

        self.assertEqual(
            second_response.status_code,
            409,
        )

    # ==================================================
    # READINESS AND INTEGRITY INDEPENDENCE
    # ==================================================

    def test_hardening_source_revocation_diagnostics(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        self.modify_source(
            version_id,

            verification_status="rejected",
        )

        readiness_response = (
            self.admin_request(
                "GET",

                (
                    f"{BASE_PATH}/versions/"
                    f"{version_id}/readiness"
                    "?require_illustrations=true"
                ),
            )
        )

        integrity_response = (
            self.admin_request(
                "GET",

                (
                    f"{BASE_PATH}/versions/"
                    f"{version_id}/integrity"
                ),
            )
        )

        self.assertEqual(
            readiness_response.status_code,
            200,
        )

        self.assertEqual(
            integrity_response.status_code,
            200,
        )

        self.assertFalse(
            readiness_response.json()[
                "is_ready"
            ]
        )

        self.assertTrue(
            integrity_response.json()[
                "fingerprint_matches"
            ]
        )

    def test_hardening_withdrawal_after_source_revocation(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        self.modify_source(
            version_id,

            verification_status="rejected",
        )

        response = self.admin_request(
            "POST",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/withdraw"
            ),

            payload={
                "withdrawal_reason": (
                    "Supporting source permission revoked."
                ),
            },
        )

        self.assertEqual(
            response.status_code,
            200,

            response.text,
        )

        self.assertEqual(
            response.json()["status"],
            "withdrawn",
        )


if __name__ == "__main__":

    print(
        "\nAdministrator API hardening database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)