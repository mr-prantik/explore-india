import unittest
import uuid

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from types import SimpleNamespace

from unittest.mock import (
    Mock,
    patch,
)

import jwt

from fastapi.testclient import TestClient

from sqlalchemy import (
    delete,
    select,
    update,
)

import test_storybook_lifecycle_postgres as lifecycle_tests

from app.main import app

from app.database import (
    get_db,
    settings,
)

from app.security import (
    create_access_token,
)

from app.models import (
    Parent,
    StoryVersion,
    StoryPage,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


BASE_PATH = "/api/admin/storybooks"

ROUTER_MODULE = (
    "app.routers.admin_storybooks"
)


class TestAdminStorybookAPI(
    lifecycle_tests.TestStorybookLifecyclePostgres
):

    def setUp(self):

        super().setUp()

        verify_test_database()

        administrator = self.db.get(
            Parent,

            self.administrator_id,
        )

        self.assertIsNotNone(
            administrator
        )

        self.administrator_email = (
            administrator.email
        )

        # ------------------------------------------------
        # 1. Override the database dependency
        # ------------------------------------------------

        self.previous_overrides = (
            app.dependency_overrides.copy()
        )

        def override_get_db():

            db = TestSessionLocal()

            try:

                yield db

            finally:

                db.close()

        app.dependency_overrides[
            get_db
        ] = override_get_db

        self.addCleanup(
            self.restore_dependency_overrides
        )

        # ------------------------------------------------
        # 2. Configure authentication settings
        # ------------------------------------------------

        self.auth_settings_patch = patch(
            "app.dependencies.settings",

            SimpleNamespace(
                JWT_SECRET_KEY=(
                    settings.JWT_SECRET_KEY
                ),

                ADMIN_EMAILS=(
                    self.administrator_email
                ),
            ),
        )

        self.mock_auth_settings = (
            self.auth_settings_patch.start()
        )

        self.addCleanup(
            self.auth_settings_patch.stop
        )

        # ------------------------------------------------
        # 3. Create JWT authentication token
        # ------------------------------------------------

        self.administrator_token = (
            create_access_token(
                self.administrator_id
            )
        )

        # ------------------------------------------------
        # 4. Mock the AI provider factory
        # ------------------------------------------------

        self.provider_factory_patch = patch(
            f"{ROUTER_MODULE}.get_storybook_provider",

            return_value=self.provider,
        )

        self.mock_provider_factory = (
            self.provider_factory_patch.start()
        )

        self.addCleanup(
            self.provider_factory_patch.stop
        )

        # ------------------------------------------------
        # 5. Create the FastAPI test client
        # ------------------------------------------------

        # Do not enter the TestClient lifespan context.
        # API requests use the overridden test database
        # dependency, without running application startup.

        self.client = TestClient(app)

        self.addCleanup(
            self.client.close
        )

    # ==================================================
    # FIXTURE HELPERS
    # ==================================================

    def restore_dependency_overrides(self):

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            self.previous_overrides
        )

    def prepare_api_provider(self):
        """
        Initialize the existing simulated
        storybook provider without persistence.
        """

        self.generate()

        if isinstance(self.provider, Mock):

            self.provider.reset_mock()

        self.mock_provider_factory.reset_mock()

    def create_test_parent(
        self,
        verified=True,
    ):

        parent_id = uuid.uuid4()

        parent = Parent(
            id=parent_id,

            email=(
                f"storybook-api-"
                f"{parent_id.hex}@example.com"
            ),

            password_hash="integration-test-only",

            is_verified=verified,
        )

        def cleanup():

            self.db.rollback()

            verify_test_database()

            with TestSessionLocal() as cleanup_db:

                cleanup_db.execute(
                    delete(Parent)
                    .where(
                        Parent.id == parent_id
                    )
                )

                cleanup_db.commit()

        self.addCleanup(cleanup)

        self.db.add(parent)

        self.db.commit()

        return parent_id

    def generation_payload(self):

        return {
            "destination_id": str(
                self.destination_id
            ),

            "category_id": str(
                self.category_id
            ),

            "age_band": "4-6",

            "language_code": "en",
        }

    def review_payload(
        self,
        decision="approved",
    ):

        return {
            "decision": decision,

            "review_notes": (
                "Verified educational accuracy, "
                "supporting evidence and child safety."
            ),
        }

    def request(
        self,
        method,
        path,
        token=None,
        payload=None,
    ):

        # Release the fixture session transaction
        # before making a request using a separate
        # API database session.

        self.db.rollback()

        headers = {}

        if token is not None:

            headers["Authorization"] = (
                f"Bearer {token}"
            )

        arguments = {
            "headers": headers,
        }

        if payload is not None:

            arguments["json"] = payload

        return self.client.request(
            method,

            path,

            **arguments,
        )

    def admin_request(
        self,
        method,
        path,
        payload=None,
    ):

        return self.request(
            method=method,

            path=path,

            token=self.administrator_token,

            payload=payload,
        )

    def protected_endpoints(self):

        nonexistent_id = uuid.uuid4()

        return [
            (
                "GET",
                f"{BASE_PATH}/",
                None,
            ),
            (
                "POST",
                f"{BASE_PATH}/generate",
                self.generation_payload(),
            ),
            (
                "GET",
                f"{BASE_PATH}/{nonexistent_id}/versions",
                None,
            ),
            (
                "GET",
                f"{BASE_PATH}/versions/{nonexistent_id}",
                None,
            ),
            (
                "GET",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/readiness"
                ),
                None,
            ),
            (
                "GET",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/integrity"
                ),
                None,
            ),
            (
                "POST",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/submit"
                ),
                None,
            ),
            (
                "PATCH",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/review"
                ),
                self.review_payload(),
            ),
            (
                "POST",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/publish"
                ),
                None,
            ),
            (
                "POST",
                (
                    f"{BASE_PATH}/versions/"
                    f"{nonexistent_id}/withdraw"
                ),
                {
                    "withdrawal_reason": (
                        "Withdrawn for content review."
                    ),
                },
            ),
        ]

    # ==================================================
    # AUTHENTICATION AND AUTHORIZATION
    # ==================================================

    def test_api_all_endpoints_require_authentication(
        self,
    ):

        for method, path, payload in (
            self.protected_endpoints()
        ):

            with self.subTest(
                method=method,
                path=path,
            ):

                response = self.request(
                    method=method,

                    path=path,

                    payload=payload,
                )

                self.assertEqual(
                    response.status_code,
                    401,

                    response.text,
                )

        self.mock_provider_factory.assert_not_called()

    def test_api_all_endpoints_block_non_admins(
        self,
    ):

        parent_id = self.create_test_parent()

        token = create_access_token(
            parent_id
        )

        for method, path, payload in (
            self.protected_endpoints()
        ):

            with self.subTest(
                method=method,
                path=path,
            ):

                response = self.request(
                    method=method,

                    path=path,

                    token=token,

                    payload=payload,
                )

                self.assertEqual(
                    response.status_code,
                    403,

                    response.text,
                )

        self.mock_provider_factory.assert_not_called()

    def test_api_invalid_jwt(self):

        response = self.request(
            method="GET",

            path=f"{BASE_PATH}/",

            token="invalid-token",
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_api_expired_jwt(self):

        now = datetime.now(
            timezone.utc
        )

        token = jwt.encode(
            {
                "sub": str(
                    self.administrator_id
                ),

                "iat": now - timedelta(hours=2),

                "exp": now - timedelta(hours=1),
            },

            settings.JWT_SECRET_KEY,

            algorithm="HS256",
        )

        response = self.request(
            method="GET",

            path=f"{BASE_PATH}/",

            token=token,
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_api_wrong_jwt_signature(self):

        now = datetime.now(
            timezone.utc
        )

        token = jwt.encode(
            {
                "sub": str(
                    self.administrator_id
                ),

                "exp": now + timedelta(minutes=10),
            },

            "incorrect-test-signing-key-123456789",

            algorithm="HS256",
        )

        response = self.request(
            method="GET",

            path=f"{BASE_PATH}/",

            token=token,
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_api_nonexistent_account(self):

        token = create_access_token(
            uuid.uuid4()
        )

        response = self.request(
            method="GET",

            path=f"{BASE_PATH}/",

            token=token,
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_api_unverified_administrator(self):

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

        response = self.admin_request(
            "GET",

            f"{BASE_PATH}/",
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_api_revoked_administrator_access(self):

        self.mock_auth_settings.ADMIN_EMAILS = ""

        self.mock_lifecycle_settings.ADMIN_EMAILS = ""

        response = self.admin_request(
            "GET",

            f"{BASE_PATH}/",
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    # ==================================================
    # STORYBOOK LISTING
    # ==================================================

    def test_api_admin_storybook_listing(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook_id = version.storybook_id

        response = self.admin_request(
            "GET",

            f"{BASE_PATH}/",
        )

        self.assertEqual(
            response.status_code,
            200,

            response.text,
        )

        ids = {
            item["id"]
            for item in response.json()["items"]
        }

        self.assertIn(
            str(storybook_id),
            ids,
        )

    def test_api_version_listing(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook_id = version.storybook_id

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/"
                f"{storybook_id}/versions"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,

            response.text,
        )

        self.assertGreaterEqual(
            response.json()["total"],
            1,
        )

    def test_api_storybook_detail(self):

        version_id = self.create_draft()

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,

            response.text,
        )

        data = response.json()

        self.assertEqual(
            data["id"],
            str(version_id),
        )

        self.assertGreater(
            len(data["pages"]),
            0,
        )

        self.assertGreater(
            len(data["activities"]),
            0,
        )

        self.assertGreater(
            len(data["source_references"]),
            0,
        )

    def test_api_missing_storybook_version(self):

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{uuid.uuid4()}"
            ),
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    # ==================================================
    # REQUEST VALIDATION
    # ==================================================

    def test_api_invalid_version_uuid(self):

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                "invalid-uuid"
            ),
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_api_invalid_pagination(self):

        response = self.admin_request(
            "GET",

            f"{BASE_PATH}/?limit=101",
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_api_invalid_generation_age_band(self):

        payload = self.generation_payload()

        payload["age_band"] = "11-14"

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=payload,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.mock_provider_factory.assert_not_called()

    def test_api_unsupported_generation_language(
        self,
    ):

        payload = self.generation_payload()

        payload["language_code"] = "hi"

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=payload,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.mock_provider_factory.assert_not_called()

    def test_api_generation_status_spoofing_blocked(
        self,
    ):

        payload = self.generation_payload()

        payload["status"] = "published"

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=payload,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_api_reviewer_identity_spoofing_blocked(
        self,
    ):

        version_id = self.create_draft()

        payload = self.review_payload()

        payload["reviewed_by"] = str(
            uuid.uuid4()
        )

        response = self.admin_request(
            "PATCH",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/review"
            ),

            payload=payload,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    # ==================================================
    # ACTUAL GENERATION
    # ==================================================

    def test_api_generate_storybook_draft(self):

        self.prepare_api_provider()

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=(
                self.generation_payload()
            ),
        )

        self.assertEqual(
            response.status_code,
            201,

            response.text,
        )

        data = response.json()

        version_id = uuid.UUID(
            data["story_version_id"]
        )

        version = self.get_version(
            version_id
        )

        self.assertEqual(
            version.status,
            "draft",
        )

        self.assertTrue(
            data["requires_human_review"]
        )

        self.assertIsNone(
            version.published_at
        )

        self.assertIsNone(
            version.approved_content_fingerprint
        )

        self.mock_provider_factory.assert_called_once()

    def test_api_provider_unavailable(self):

        self.mock_provider_factory.side_effect = (
            RuntimeError(
                "Simulated provider initialization failure."
            )
        )

        response = self.admin_request(
            "POST",

            f"{BASE_PATH}/generate",

            payload=(
                self.generation_payload()
            ),
        )

        self.assertEqual(
            response.status_code,
            503,

            response.text,
        )

    # ==================================================
    # READINESS AND INTEGRITY DIAGNOSTICS
    # ==================================================

    def test_api_successful_readiness_report(self):

        version_id = self.create_draft()

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/readiness"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.json()["is_ready"]
        )

    def test_api_failed_readiness_report(self):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/readiness"
                "?require_illustrations=true"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertFalse(
            response.json()["is_ready"]
        )

        self.assertGreater(
            len(response.json()["issues"]),
            0,
        )

    def test_api_draft_integrity_report(self):

        version_id = self.create_draft()

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/integrity"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["integrity_status"],
            "missing_approval",
        )

    def test_api_approved_integrity_report(self):

        version_id = (
            self.create_approved_version()
        )

        response = self.admin_request(
            "GET",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/integrity"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.json()[
                "fingerprint_matches"
            ]
        )

    # ==================================================
    # STORYBOOK LIFECYCLE
    # ==================================================

    def test_api_complete_lifecycle(self):

        version_id = self.create_draft()

        version_path = (
            f"{BASE_PATH}/versions/{version_id}"
        )

        submission = self.admin_request(
            "POST",

            f"{version_path}/submit",
        )

        self.assertEqual(
            submission.status_code,
            200,

            submission.text,
        )

        self.assertEqual(
            submission.json()["status"],
            "pending_review",
        )

        approval = self.admin_request(
            "PATCH",

            f"{version_path}/review",

            payload=self.review_payload(),
        )

        self.assertEqual(
            approval.status_code,
            200,

            approval.text,
        )

        self.assertEqual(
            approval.json()["status"],
            "approved",
        )

        publication = self.admin_request(
            "POST",

            f"{version_path}/publish",
        )

        self.assertEqual(
            publication.status_code,
            200,

            publication.text,
        )

        self.assertEqual(
            publication.json()["status"],
            "published",
        )

        withdrawal = self.admin_request(
            "POST",

            f"{version_path}/withdraw",

            payload={
                "withdrawal_reason": (
                    "Withdrawn during administrator review."
                ),
            },
        )

        self.assertEqual(
            withdrawal.status_code,
            200,

            withdrawal.text,
        )

        self.assertEqual(
            withdrawal.json()["status"],
            "withdrawn",
        )

        version = self.get_version(
            version_id
        )

        self.assertEqual(
            version.status,
            "withdrawn",
        )

        self.assertEqual(
            version.reviewed_by,
            self.administrator_id,
        )

        self.assertEqual(
            version.published_by,
            self.administrator_id,
        )

        self.assertEqual(
            version.withdrawn_by,
            self.administrator_id,
        )

    def test_api_storybook_rejection(self):

        version_id = self.create_draft()

        self.submit_version(
            version_id
        )

        response = self.admin_request(
            "PATCH",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/review"
            ),

            payload=self.review_payload(
                decision="rejected"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["status"],
            "rejected",
        )

    def test_api_cannot_publish_draft(self):

        version_id = self.create_draft()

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

        self.assertEqual(
            self.get_version(
                version_id
            ).status,
            "draft",
        )

    def test_api_missing_illustrations_block_approval(
        self,
    ):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        self.submit_version(
            version_id
        )

        response = self.admin_request(
            "PATCH",

            (
                f"{BASE_PATH}/versions/"
                f"{version_id}/review"
            ),

            payload=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            409,
        )

        self.assertEqual(
            self.get_version(
                version_id
            ).status,
            "pending_review",
        )

    # ==================================================
    # PUBLICATION SECURITY
    # ==================================================

    def test_api_modified_content_blocks_publication(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        page = self.db.execute(
            select(StoryPage)
            .where(
                StoryPage.story_version_id
                == version_id
            )
            .limit(1)
        ).scalar_one()

        page.illustration_url = (
            "https://example.com/"
            "modified-after-approval.png"
        )

        self.db.commit()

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

            response.text,
        )

        self.assertEqual(
            self.get_version(
                version_id
            ).status,
            "approved",
        )

    def test_api_revoked_source_blocks_publication(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        self.modify_source(
            version_id,

            verification_status="rejected",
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

            response.text,
        )

        self.assertEqual(
            self.get_version(
                version_id
            ).status,
            "approved",
        )


if __name__ == "__main__":

    print(
        "\nAdministrator storybook API database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)