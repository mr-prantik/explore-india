
import unittest
import uuid

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app

from app.database import (
    get_db,
    settings,
)

from app.models import (
    Parent,
    KnowledgeSource,
)

from app.security import create_access_token

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


BASE_URL = "/api/admin/knowledge-sources"


class TestSourceReviewAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe test database configuration."
            )

        print(
            "\nSource review API database:",
            database_name,
        )

    def setUp(self):

        self.admin_id = uuid.uuid4()
        self.parent_id = uuid.uuid4()
        self.unverified_id = uuid.uuid4()
        self.source_id = uuid.uuid4()

        self.admin_email = (
            f"admin-{self.admin_id}@example.com"
        )

        self.parent_email = (
            f"parent-{self.parent_id}@example.com"
        )

        self.unverified_email = (
            f"unverified-{self.unverified_id}@example.com"
        )

        self.source_url = (
            f"https://example.com/source/{self.source_id}"
        )

        self.review_url = (
            f"{BASE_URL}/{self.source_id}/review"
        )

        # Preserve application settings.

        self.addCleanup(
            setattr,
            settings,
            "ADMIN_EMAILS",
            settings.ADMIN_EMAILS,
        )

        self.addCleanup(
            setattr,
            settings,
            "JWT_SECRET_KEY",
            settings.JWT_SECRET_KEY,
        )

        settings.ADMIN_EMAILS = (
            self.admin_email
            + ","
            + self.unverified_email
        )

        settings.JWT_SECRET_KEY = (
            uuid.uuid4().hex
            + uuid.uuid4().hex
        )

        # Redirect database dependencies to the
        # isolated PostgreSQL test database.

        original_overrides = dict(
            app.dependency_overrides
        )

        self.addCleanup(
            self.restore_overrides,
            original_overrides,
        )

        app.dependency_overrides[get_db] = (
            self.override_get_db
        )

        self.addCleanup(
            self.cleanup_fixtures
        )

        # Create temporary database fixtures.

        with TestSessionLocal() as db:

            db.add_all([
                Parent(
                    id=self.admin_id,
                    email=self.admin_email,
                    password_hash="simulated-test-hash",
                    is_verified=True,
                ),

                Parent(
                    id=self.parent_id,
                    email=self.parent_email,
                    password_hash="simulated-test-hash",
                    is_verified=True,
                ),

                Parent(
                    id=self.unverified_id,
                    email=self.unverified_email,
                    password_hash="simulated-test-hash",
                    is_verified=False,
                ),

                KnowledgeSource(
                    id=self.source_id,
                    publisher="Simulated Test Publisher",
                    source_title="Simulated Test Source",
                    source_url=self.source_url,
                    verification_status="pending",
                ),
            ])

            db.commit()

        # Mock only external source verification.

        url_patcher = patch(
            "app.services.source_review.validate_source_url",
            side_effect=lambda url: url == self.source_url,
        )

        self.mock_url = url_patcher.start()

        self.addCleanup(url_patcher.stop)

        robots_patcher = patch(
            "app.services.source_review."
            "check_source_robots_permission",
            return_value=(
                True,
                "Simulated robots permission granted.",
            ),
        )

        self.mock_robots = robots_patcher.start()

        self.addCleanup(robots_patcher.stop)

        # Do not enter the TestClient context manager.
        # This avoids starting the application lifespan,
        # which currently checks the application DB.

        self.client = TestClient(app)

        self.addCleanup(self.client.close)

        self.admin_headers = self.auth_headers(
            self.admin_id
        )

        self.parent_headers = self.auth_headers(
            self.parent_id
        )

        self.unverified_headers = self.auth_headers(
            self.unverified_id
        )

        self.payload = {
            "decision": "approved",

            "license_name": "Simulated Test License",
            "license_info": "Simulated usage permissions.",
            "policy_url": "https://example.com/policy",

            "automated_retrieval_allowed": True,
            "ai_processing_allowed": True,
            "evidence_storage_allowed": True,
            "educational_adaptation_allowed": True,
            "commercial_use_allowed": True,

            "attribution_required": True,
            "attribution_text": "Simulated Test Publisher",

            "permission_expires_at": (
                datetime.now(timezone.utc)
                + timedelta(days=30)
            ).isoformat(),

            "review_notes": (
                "Simulated licensing review for testing."
            ),
        }

    # ---------------------------------------------
    # Test helpers
    # ---------------------------------------------

    @staticmethod
    def override_get_db():

        db = TestSessionLocal()

        try:

            yield db

        finally:

            db.close()

    @staticmethod
    def restore_overrides(original):

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            original
        )

    @staticmethod
    def auth_headers(parent_id):

        token = create_access_token(
            parent_id
        )

        return {
            "Authorization": f"Bearer {token}"
        }

    def cleanup_fixtures(self):

        verify_test_database()

        with TestSessionLocal() as db:

            db.execute(
                delete(KnowledgeSource).where(
                    KnowledgeSource.id == self.source_id
                )
            )

            db.execute(
                delete(Parent).where(
                    Parent.id.in_([
                        self.admin_id,
                        self.parent_id,
                        self.unverified_id,
                    ])
                )
            )

            db.commit()

    def approve(self, **changes):

        payload = {
            **self.payload,
            **changes,
        }

        return self.client.patch(
            self.review_url,
            headers=self.admin_headers,
            json=payload,
        )

    def reject(self):

        return self.client.patch(
            self.review_url,
            headers=self.admin_headers,
            json={
                "decision": "rejected",
                "review_notes": (
                    "Simulated source rejection."
                ),
            },
        )

    def get_source(self):

        with TestSessionLocal() as db:

            source = db.get(
                KnowledgeSource,
                self.source_id,
            )

            self.assertIsNotNone(source)

            db.expunge(source)

            return source

    def assert_status(self, response, expected):

        self.assertEqual(
            response.status_code,
            expected,
            response.text,
        )

    # ---------------------------------------------
    # Authentication
    # ---------------------------------------------

    def test_unauthenticated_listing(self):

        response = self.client.get(
            f"{BASE_URL}/"
        )

        self.assert_status(response, 401)

    def test_unauthenticated_review(self):

        response = self.client.patch(
            self.review_url,
            json=self.payload,
        )

        self.assert_status(response, 401)

        self.mock_robots.assert_not_called()

    def test_invalid_jwt(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": "Bearer invalid-token"
            },
        )

        self.assert_status(response, 401)

    def test_expired_jwt(self):

        token = jwt.encode(
            {
                "sub": str(self.admin_id),
                "exp": (
                    datetime.now(timezone.utc)
                    - timedelta(minutes=5)
                ),
            },
            settings.JWT_SECRET_KEY,
            algorithm="HS256",
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assert_status(response, 401)

    def test_wrong_jwt_signature(self):

        token = jwt.encode(
            {
                "sub": str(self.admin_id),
                "exp": (
                    datetime.now(timezone.utc)
                    + timedelta(minutes=5)
                ),
            },
            "incorrect-signing-key-" * 3,
            algorithm="HS256",
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assert_status(response, 401)

    def test_nonexistent_account(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.auth_headers(
                uuid.uuid4()
            ),
        )

        self.assert_status(response, 401)

    # ---------------------------------------------
    # Administrator authorization
    # ---------------------------------------------

    def test_non_admin_listing_forbidden(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.parent_headers,
        )

        self.assert_status(response, 403)

    def test_non_admin_approval_forbidden(self):

        response = self.client.patch(
            self.review_url,
            headers=self.parent_headers,
            json=self.payload,
        )

        self.assert_status(response, 403)

        self.mock_robots.assert_not_called()

    def test_non_admin_rejection_forbidden(self):

        response = self.client.patch(
            self.review_url,
            headers=self.parent_headers,
            json={
                "decision": "rejected"
            },
        )

        self.assert_status(response, 403)

    def test_unverified_admin_blocked(self):

        response = self.client.patch(
            self.review_url,
            headers=self.unverified_headers,
            json=self.payload,
        )

        self.assert_status(response, 401)

        self.mock_robots.assert_not_called()

    def test_revoked_admin_access(self):

        settings.ADMIN_EMAILS = ""

        response = self.approve()

        self.assert_status(response, 403)

        self.mock_robots.assert_not_called()

    # ---------------------------------------------
    # Source listing
    # ---------------------------------------------

    def test_admin_listing_success(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
        )

        self.assert_status(response, 200)

        sources = response.json()

        source = next(
            item for item in sources
            if item["id"] == str(self.source_id)
        )

        self.assertEqual(
            source["verification_status"],
            "pending",
        )

        self.assertEqual(
            len(source),
            23,
        )

        self.assertIsNone(
            source["ai_processing_allowed"]
        )

    def test_pending_status_filter(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "status": "pending"
            },
        )

        self.assert_status(response, 200)

        sources = response.json()

        self.assertIn(
            str(self.source_id),
            [source["id"] for source in sources],
        )

        self.assertTrue(
            all(
                source["verification_status"] == "pending"
                for source in sources
            )
        )

    def test_approved_status_filter(self):

        self.assert_status(
            self.approve(),
            200,
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "status": "approved"
            },
        )

        self.assert_status(response, 200)

        self.assertIn(
            str(self.source_id),
            [
                source["id"]
                for source in response.json()
            ],
        )

    def test_invalid_status_filter(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "status": "invalid"
            },
        )

        self.assert_status(response, 422)

    # ---------------------------------------------
    # Successful approval
    # ---------------------------------------------

    def test_admin_approval_success(self):

        response = self.approve()

        self.assert_status(response, 200)

        source = response.json()

        self.assertEqual(
            source["verification_status"],
            "approved",
        )

        self.assertEqual(
            source["reviewed_by"],
            str(self.admin_id),
        )

        self.mock_robots.assert_called_once_with(
            self.source_url
        )

        self.assertEqual(
            self.get_source().verification_status,
            "approved",
        )

    def test_all_permission_fields_persisted(self):

        response = self.approve()

        self.assert_status(response, 200)

        source = self.get_source()

        for field in [
            "automated_retrieval_allowed",
            "ai_processing_allowed",
            "evidence_storage_allowed",
            "educational_adaptation_allowed",
            "commercial_use_allowed",
        ]:

            with self.subTest(field=field):

                self.assertIs(
                    getattr(source, field),
                    True,
                )

                self.assertIs(
                    response.json()[field],
                    True,
                )

    def test_license_and_attribution_persisted(self):

        response = self.approve()

        self.assert_status(response, 200)

        source = self.get_source()

        for field in [
            "license_name",
            "license_info",
            "policy_url",
            "attribution_required",
            "attribution_text",
        ]:

            with self.subTest(field=field):

                self.assertEqual(
                    getattr(source, field),
                    self.payload[field],
                )

    def test_permission_expiration_persisted(self):

        response = self.approve()

        self.assert_status(response, 200)

        self.assertEqual(
            self.get_source().permission_expires_at,
            datetime.fromisoformat(
                self.payload["permission_expires_at"]
            ),
        )

    def test_backend_generated_audit_fields(self):

        response = self.approve()

        self.assert_status(response, 200)

        source = response.json()

        self.assertTrue(
            source["robots_allowed"]
        )

        self.assertEqual(
            source["reviewed_by"],
            str(self.admin_id),
        )

        for field in [
            "reviewed_at",
            "permission_reviewed_at",
            "robots_checked_at",
        ]:

            with self.subTest(field=field):

                self.assertIsNotNone(
                    source[field]
                )

                timestamp = datetime.fromisoformat(
                    source[field].replace(
                        "Z",
                        "+00:00",
                    )
                )

                self.assertIsNotNone(
                    timestamp.utcoffset()
                )

    # ---------------------------------------------
    # Request validation
    # ---------------------------------------------

    def test_missing_license_name(self):

        response = self.approve(
            license_name=None
        )

        self.assert_status(response, 422)

        self.mock_robots.assert_not_called()

    def test_missing_permission(self):

        response = self.approve(
            ai_processing_allowed=None
        )

        self.assert_status(response, 422)

        self.mock_robots.assert_not_called()

    def test_denied_permission(self):

        response = self.approve(
            commercial_use_allowed=False
        )

        self.assert_status(response, 422)

        self.mock_robots.assert_not_called()

    def test_invalid_permission_type(self):

        response = self.approve(
            evidence_storage_allowed="true"
        )

        self.assert_status(response, 422)

        self.mock_robots.assert_not_called()

    def test_missing_attribution_text(self):

        response = self.approve(
            attribution_required=True,
            attribution_text=None,
        )

        self.assert_status(response, 422)

    def test_expired_permission(self):

        response = self.approve(
            permission_expires_at=(
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ).isoformat()
        )

        self.assert_status(response, 422)

    def test_naive_permission_expiration(self):

        response = self.approve(
            permission_expires_at=(
                "2030-01-01T10:00:00"
            )
        )

        self.assert_status(response, 422)

    def test_invalid_policy_url(self):

        response = self.approve(
            policy_url="http://example.com/policy"
        )

        self.assert_status(response, 400)

        self.mock_robots.assert_not_called()

    def test_policy_url_with_credentials(self):

        response = self.approve(
            policy_url=(
                "https://user:password@example.com/"
            )
        )

        self.assert_status(response, 400)

        self.mock_robots.assert_not_called()

    def test_invalid_decision(self):

        response = self.approve(
            decision="pending"
        )

        self.assert_status(response, 422)

    def test_invalid_source_uuid(self):

        response = self.client.patch(
            f"{BASE_URL}/invalid-uuid/review",
            headers=self.admin_headers,
            json=self.payload,
        )

        self.assert_status(response, 422)

    def test_nonexistent_source(self):

        response = self.client.patch(
            f"{BASE_URL}/{uuid.uuid4()}/review",
            headers=self.admin_headers,
            json=self.payload,
        )

        self.assert_status(response, 404)

    def test_backend_audit_field_spoofing(self):

        protected_fields = {
            "reviewed_by": str(self.parent_id),
            "reviewed_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "permission_reviewed_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "robots_allowed": True,
            "robots_checked_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "verification_status": "approved",
        }

        for field, value in protected_fields.items():

            with self.subTest(field=field):

                response = self.approve(
                    **{field: value}
                )

                self.assert_status(
                    response,
                    422,
                )

        self.mock_robots.assert_not_called()

        self.assertEqual(
            self.get_source().verification_status,
            "pending",
        )

    # ---------------------------------------------
    # Robots verification
    # ---------------------------------------------

    def test_robots_denial_blocks_approval(self):

        self.mock_robots.return_value = (
            False,
            "Simulated robots denial.",
        )

        response = self.approve()

        self.assert_status(response, 400)

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "pending",
        )

        self.assertFalse(
            source.robots_allowed
        )

        self.assertIsNone(
            source.permission_reviewed_at
        )

        self.assertIsNone(
            source.ai_processing_allowed
        )

        self.assertIn(
            "Simulated robots denial.",
            source.review_notes,
        )

    def test_robots_failure_revokes_approval(self):

        self.assert_status(
            self.approve(),
            200,
        )

        self.mock_robots.return_value = (
            False,
            "Simulated robots policy change.",
        )

        response = self.approve()

        self.assert_status(response, 400)

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "pending",
        )

        self.assertFalse(
            source.robots_allowed
        )

    # ---------------------------------------------
    # Rejection and revocation
    # ---------------------------------------------

    def test_admin_rejection_success(self):

        response = self.reject()

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["verification_status"],
            "rejected",
        )

        self.assertEqual(
            self.get_source().verification_status,
            "rejected",
        )

        self.mock_robots.assert_not_called()

    def test_approved_source_revocation(self):

        self.assert_status(
            self.approve(),
            200,
        )

        response = self.reject()

        self.assert_status(response, 200)

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "rejected",
        )

        self.assertTrue(
            source.ai_processing_allowed
        )

    def test_reapproval_after_rejection(self):

        self.assert_status(
            self.reject(),
            200,
        )

        response = self.approve()

        self.assert_status(response, 200)

        self.assertEqual(
            self.get_source().verification_status,
            "approved",
        )

    def test_rejection_without_permissions(self):

        response = self.client.patch(
            self.review_url,
            headers=self.admin_headers,
            json={
                "decision": "rejected"
            },
        )

        self.assert_status(response, 200)

        self.assertEqual(
            self.get_source().verification_status,
            "rejected",
        )

        self.mock_robots.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
