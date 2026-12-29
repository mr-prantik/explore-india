import secrets
import unittest
import uuid

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from app.database import get_db, settings

from app.security import create_access_token

from app.test_database import (
    TestSessionLocal,
    test_engine,
    verify_test_database,
)

from app.models.parent import Parent
from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource
from app.models.knowledge_fact import KnowledgeFact


BASE_URL = "/api/admin/knowledge-facts"


def override_get_db():

    db = TestSessionLocal()

    try:

        yield db

    finally:

        db.close()


PERMISSIONS = (
            "automated_retrieval_allowed",
            "ai_processing_allowed",
            "evidence_storage_allowed",
            "educational_adaptation_allowed",
            "commercial_use_allowed",
        )


class TestFactReviewAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe API testing database."
            )

        print(
            "\nAPI integration database:",
            database_name,
        )

    def setUp(self):

        self.admin_id = uuid.uuid4()
        self.parent_id = uuid.uuid4()
        self.unverified_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.source_id = uuid.uuid4()
        self.fact_id = uuid.uuid4()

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
            "https://example.com/test-source"
        )

        self.now = datetime.now(timezone.utc)

        self.addCleanup(
            self.cleanup_records
        )

        # Use a temporary administrator allowlist.

        admin_patcher = patch.object(
            settings,
            "ADMIN_EMAILS",
            f"{self.admin_email},{self.unverified_email}",
        )

        admin_patcher.start()

        self.addCleanup(
            admin_patcher.stop
        )

        # Use a temporary JWT signing key.
        # Never expose or reuse the real application key.

        self.test_jwt_secret = secrets.token_hex(32)

        jwt_patcher = patch.object(
            settings,
            "JWT_SECRET_KEY",
            self.test_jwt_secret,
        )

        jwt_patcher.start()

        self.addCleanup(
            jwt_patcher.stop
        )

        # Permit only the simulated fixture URL
        # within this test environment.

        url_patcher = patch(
            "app.services.fact_review.validate_source_url",
            side_effect=lambda url: url == self.source_url,
        )

        url_patcher.start()

        self.addCleanup(
            url_patcher.stop
        )

        # Preserve existing dependency overrides.

        original_overrides = (
            app.dependency_overrides.copy()
        )

        self.addCleanup(
            self.restore_overrides,
            original_overrides,
        )

        app.dependency_overrides[get_db] = (
            override_get_db
        )

        self.create_test_records()

        self.admin_token = create_access_token(
            self.admin_id
        )

        self.parent_token = create_access_token(
            self.parent_id
        )

        self.unverified_token = create_access_token(
            self.unverified_id
        )

        self.admin_headers = {
            "Authorization": (
                f"Bearer {self.admin_token}"
            )
        }

        self.parent_headers = {
            "Authorization": (
                f"Bearer {self.parent_token}"
            )
        }

        # Avoid invoking the application lifespan,
        # which checks the application database.

        self.client = TestClient(app)

        self.addCleanup(
            self.client.close
        )

    def restore_overrides(self, original_overrides):

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            original_overrides
        )

    def create_test_records(self):

        with TestSessionLocal() as db:

            admin = Parent(
                id=self.admin_id,
                email=self.admin_email,
                password_hash="test-only-unused-hash",
                is_verified=True,
            )

            parent = Parent(
                id=self.parent_id,
                email=self.parent_email,
                password_hash="test-only-unused-hash",
                is_verified=True,
            )

            unverified = Parent(
                id=self.unverified_id,
                email=self.unverified_email,
                password_hash="test-only-unused-hash",
                is_verified=False,
            )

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
                name=f"Test Geography {self.category_id}",
                slug=f"test-geography-{self.category_id}",
                description="API testing category.",
                icon="map",
            )

            db.add_all([
                admin,
                parent,
                unverified,
                destination,
                category,
            ])

            db.flush()

            source = KnowledgeSource(
                id=self.source_id,
                publisher="Simulated API Test Publisher",
                source_title="Simulated API Test Source",
                source_url=self.source_url,
                verification_status="approved",
                license_name="Simulated test license",
                automated_retrieval_allowed=True,
                ai_processing_allowed=True,
                evidence_storage_allowed=True,
                educational_adaptation_allowed=True,
                commercial_use_allowed=True,
                attribution_required=True,
                attribution_text="Simulated test attribution.",
                permission_reviewed_at=self.now,
                permission_expires_at=self.now + timedelta(days=30),
                license_info="Simulated test permission.",
                policy_url="https://example.com/policy",
                robots_allowed=True,
                robots_checked_at=self.now,
                reviewed_by=self.admin_id,
                reviewed_at=self.now,
                review_notes="Simulated source review.",
            )

            db.add(source)

            db.flush()

            fact = KnowledgeFact(
                id=self.fact_id,
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text="Rajasthan is a state in India.",
                evidence_excerpt=(
                    "Rajasthan is a state in India."
                ),
                source_locator=self.source_url,
                review_status="pending",
            )

            db.add(fact)

            db.commit()

    def cleanup_records(self):

        with TestSessionLocal() as db:

            db.execute(
                delete(KnowledgeFact).where(
                    KnowledgeFact.id == self.fact_id
                )
            )

            db.execute(
                delete(KnowledgeSource).where(
                    KnowledgeSource.id == self.source_id
                )
            )

            db.execute(
                delete(Destination).where(
                    Destination.id == self.destination_id
                )
            )

            db.execute(
                delete(LearningCategory).where(
                    LearningCategory.id == self.category_id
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

    def review_payload(self, decision="approved"):

        return {
            "decision": decision,
            "review_notes": (
                "Verified against supporting test evidence."
            ),
        }

    def review_url(self):

        return (
            f"{BASE_URL}/{self.fact_id}/review"
        )

    def assert_fact_pending(self):

        with TestSessionLocal() as db:

            fact = db.get(
                KnowledgeFact,
                self.fact_id,
            )

            self.assertEqual(
                fact.review_status,
                "pending",
            )

            self.assertIsNone(
                fact.reviewed_by
            )

    def test_unauthenticated_listing(self):

        response = self.client.get(
            f"{BASE_URL}/"
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_unauthenticated_statistics(self):

        response = self.client.get(
            f"{BASE_URL}/statistics"
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_unauthenticated_fact_detail(self):

        response = self.client.get(
            f"{BASE_URL}/{self.fact_id}"
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_unauthenticated_review(self):

        response = self.client.patch(
            self.review_url(),
            json=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            401,
        )

        self.assert_fact_pending()

    def test_non_admin_listing_forbidden(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.parent_headers,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_non_admin_statistics_forbidden(self):

        response = self.client.get(
            f"{BASE_URL}/statistics",
            headers=self.parent_headers,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_non_admin_fact_detail_forbidden(self):

        response = self.client.get(
            f"{BASE_URL}/{self.fact_id}",
            headers=self.parent_headers,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_non_admin_review_forbidden(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.parent_headers,
            json=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assert_fact_pending()

    def test_unverified_admin_blocked(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": (
                    f"Bearer {self.unverified_token}"
                )
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_invalid_jwt(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": "Bearer invalid-token"
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_expired_jwt(self):

        token = jwt.encode(
            {
                "sub": str(self.admin_id),
                "iat": (
                    self.now - timedelta(hours=2)
                ),
                "exp": (
                    self.now - timedelta(hours=1)
                ),
            },
            self.test_jwt_secret,
            algorithm="HS256",
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_wrong_jwt_signature(self):

        token = jwt.encode(
            {
                "sub": str(self.admin_id),
                "exp": (
                    self.now + timedelta(minutes=10)
                ),
            },
            secrets.token_hex(32),
            algorithm="HS256",
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_nonexistent_account_token(self):

        token = create_access_token(
            uuid.uuid4()
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_missing_jwt_subject(self):

        token = jwt.encode(
            {
                "exp": (
                    self.now + timedelta(minutes=10)
                )
            },
            self.test_jwt_secret,
            algorithm="HS256",
        )

        response = self.client.get(
            f"{BASE_URL}/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_admin_listing_success(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "knowledge_source_id": str(
                    self.source_id
                )
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        data = response.json()

        self.assertEqual(data["total"], 1)

        self.assertEqual(
            data["items"][0]["id"],
            str(self.fact_id),
        )

    def test_admin_statistics_success(self):

        response = self.client.get(
            f"{BASE_URL}/statistics",
            headers=self.admin_headers,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        data = response.json()

        self.assertGreaterEqual(
            data["pending"],
            1,
        )

        self.assertIn(
            "eligible_for_storybooks",
            data,
        )

    def test_admin_fact_detail_success(self):

        response = self.client.get(
            f"{BASE_URL}/{self.fact_id}",
            headers=self.admin_headers,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["id"],
            str(self.fact_id),
        )

        self.assertIn(
            "evidence_excerpt",
            response.json(),
        )

    def test_admin_approval_success(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        data = response.json()

        self.assertEqual(
            data["review_status"],
            "approved",
        )

        self.assertEqual(
            data["reviewed_by"],
            str(self.admin_id),
        )

        self.assertIsNotNone(
            data["reviewed_at"]
        )

        with TestSessionLocal() as db:

            fact = db.get(
                KnowledgeFact,
                self.fact_id,
            )

            self.assertEqual(
                fact.review_status,
                "approved",
            )

            self.assertEqual(
                fact.reviewed_by,
                self.admin_id,
            )

    def test_admin_rejection_success(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(
                decision="rejected"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["review_status"],
            "rejected",
        )

    def test_reviewer_spoofing_blocked(self):

        payload = self.review_payload()

        payload["reviewed_by"] = str(
            self.parent_id
        )

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=payload,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assert_fact_pending()

    def test_invalid_review_decision(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(
                decision="pending"
            ),
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assert_fact_pending()

    def test_missing_review_notes(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json={
                "decision": "approved"
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assert_fact_pending()

    def test_short_review_notes(self):

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json={
                "decision": "approved",
                "review_notes": "Short",
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assert_fact_pending()

    def test_invalid_status_filter(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "status": "invalid"
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_invalid_limit(self):

        for limit in [0, 101]:

            with self.subTest(limit=limit):

                response = self.client.get(
                    f"{BASE_URL}/",
                    headers=self.admin_headers,
                    params={
                        "limit": limit
                    },
                )

                self.assertEqual(
                    response.status_code,
                    422,
                )

    def test_invalid_offset(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "offset": -1
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_invalid_fact_uuid(self):

        response = self.client.get(
            f"{BASE_URL}/invalid-uuid",
            headers=self.admin_headers,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

    def test_nonexistent_fact_detail(self):

        response = self.client.get(
            f"{BASE_URL}/{uuid.uuid4()}",
            headers=self.admin_headers,
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_nonexistent_fact_review(self):

        response = self.client.patch(
            f"{BASE_URL}/{uuid.uuid4()}/review",
            headers=self.admin_headers,
            json=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_pending_source_blocks_api_approval(self):

        with TestSessionLocal() as db:

            source = db.get(
                KnowledgeSource,
                self.source_id,
            )

            source.verification_status = "pending"

            db.commit()

        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(),
        )

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assert_fact_pending()

    def test_revoked_admin_access(self):

        with patch.object(
            settings,
            "ADMIN_EMAILS",
            "",
        ):

            response = self.client.patch(
                self.review_url(),
                headers=self.admin_headers,
                json=self.review_payload(),
            )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assert_fact_pending()

    def test_valid_status_filter(self):

        response = self.client.get(
            f"{BASE_URL}/",
            headers=self.admin_headers,
            params={
                "status": "pending",
                "knowledge_source_id": str(
                    self.source_id
                ),
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["total"],
            1,
        )


    def update_source_permissions(self, **changes):
        with TestSessionLocal() as db:
            source = db.get(KnowledgeSource, self.source_id)
            for key, value in changes.items():
                setattr(source, key, value)
            db.commit()

    def test_each_denied_or_unknown_permission_blocks_api_approval(self):
        for field in PERMISSIONS:
            for value in (False, None):
                with self.subTest(field=field, value=value):
                    self.update_source_permissions(**{field: value})
                    response = self.client.patch(
                        self.review_url(),
                        headers=self.admin_headers,
                        json=self.review_payload(),
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assert_fact_pending()
                    self.update_source_permissions(**{field: True})

    def test_expired_permission_blocks_api_approval(self):
        self.update_source_permissions(
            permission_expires_at=self.now - timedelta(seconds=1)
        )
        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(),
        )
        self.assertEqual(response.status_code, 400)
        self.assert_fact_pending()

    def test_missing_attribution_blocks_api_approval(self):
        self.update_source_permissions(attribution_text=None)
        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(),
        )
        self.assertEqual(response.status_code, 400)
        self.assert_fact_pending()

    def test_rejection_after_permission_denial(self):
        self.update_source_permissions(commercial_use_allowed=False)
        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(decision="rejected"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["review_status"], "rejected")

    def test_statistics_exclude_and_restore_permission_ineligible_fact(self):
        response = self.client.patch(
            self.review_url(),
            headers=self.admin_headers,
            json=self.review_payload(),
        )
        self.assertEqual(response.status_code, 200)
        original = response.json()

        def statistics():
            response = self.client.get(
                f"{BASE_URL}/statistics", headers=self.admin_headers
            )
            self.assertEqual(response.status_code, 200)
            return response.json()

        before = statistics()
        for changes in (
            {"educational_adaptation_allowed": False},
            {"ai_processing_allowed": None},
            {"permission_expires_at": self.now - timedelta(seconds=1)},
        ):
            with self.subTest(changes=changes):
                self.update_source_permissions(**changes)
                blocked = statistics()
                self.assertEqual(blocked["approved"], before["approved"])
                self.assertEqual(
                    blocked["eligible_for_storybooks"],
                    before["eligible_for_storybooks"] - 1,
                )
                self.update_source_permissions(
                    educational_adaptation_allowed=True,
                    ai_processing_allowed=True,
                    permission_expires_at=self.now + timedelta(days=30),
                )
                self.assertEqual(
                    statistics()["eligible_for_storybooks"],
                    before["eligible_for_storybooks"],
                )

        detail = self.client.get(
            f"{BASE_URL}/{self.fact_id}", headers=self.admin_headers
        )
        self.assertEqual(detail.status_code, 200)
        for key in ("review_status", "reviewed_by", "reviewed_at", "review_notes"):
            self.assertEqual(detail.json()[key], original[key])


if __name__ == "__main__":

    try:

        unittest.main(verbosity=2)

    finally:

        test_engine.dispose()
