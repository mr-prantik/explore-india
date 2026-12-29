
import unittest
import uuid

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import delete

from app.database import settings

from app.models import (
    Parent,
    KnowledgeSource,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)

from app.services.source_review import (
    review_knowledge_source,
    list_knowledge_sources,
)

from app.services.source_permissions import (
    SourceOperation,
    SourcePermissionError,
    is_source_permitted,
)


class TestSourceReviewPostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":

            raise RuntimeError(
                "Unsafe test database configuration."
            )

        print(
            "\nSource review integration database:",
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

        self.original_admin_emails = (
            settings.ADMIN_EMAILS
        )

        self.addCleanup(
            setattr,
            settings,
            "ADMIN_EMAILS",
            self.original_admin_emails,
        )

        settings.ADMIN_EMAILS = (
            self.admin_email
            + ","
            + self.unverified_email
        )

        self.addCleanup(self.cleanup_fixtures)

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

        self.url_patcher = patch(
            "app.services.source_review.validate_source_url",
            side_effect=lambda url: url == self.source_url,
        )

        self.mock_url = self.url_patcher.start()

        self.addCleanup(self.url_patcher.stop)

        self.robots_patcher = patch(
            "app.services.source_review."
            "check_source_robots_permission",
            return_value=(
                True,
                "Simulated robots permission granted.",
            ),
        )

        self.mock_robots = self.robots_patcher.start()

        self.addCleanup(self.robots_patcher.stop)

        self.payload = {
            "source_id": self.source_id,
            "decision": "approved",
            "reviewed_by": self.admin_id,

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
            ),

            "review_notes": (
                "Simulated licensing review for testing."
            ),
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

        with TestSessionLocal() as db:

            return review_knowledge_source(
                db=db,
                **payload,
            )

    def reject(self, **changes):

        payload = {
            "source_id": self.source_id,
            "decision": "rejected",
            "reviewed_by": self.admin_id,
            "review_notes": "Simulated source rejection.",
            **changes,
        }

        with TestSessionLocal() as db:

            return review_knowledge_source(
                db=db,
                **payload,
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

    # ---------------------------------------------
    # Successful approval and persistence
    # ---------------------------------------------

    def test_successful_approval(self):

        self.approve()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "approved",
        )

        self.mock_robots.assert_called_once_with(
            self.source_url
        )

    def test_all_permissions_persisted(self):

        self.approve()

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

    def test_license_documentation_persisted(self):

        self.approve()

        source = self.get_source()

        self.assertEqual(
            source.license_name,
            self.payload["license_name"],
        )

        self.assertEqual(
            source.license_info,
            self.payload["license_info"],
        )

        self.assertEqual(
            source.policy_url,
            self.payload["policy_url"],
        )

    def test_attribution_persisted(self):

        self.approve()

        source = self.get_source()

        self.assertTrue(
            source.attribution_required
        )

        self.assertEqual(
            source.attribution_text,
            self.payload["attribution_text"],
        )

    def test_permission_expiration_persisted(self):

        self.approve()

        source = self.get_source()

        self.assertEqual(
            source.permission_expires_at,
            self.payload["permission_expires_at"],
        )

    def test_no_fixed_expiration(self):

        self.approve(
            permission_expires_at=None
        )

        source = self.get_source()

        self.assertIsNone(
            source.permission_expires_at
        )

    def test_backend_audit_fields(self):

        before = datetime.now(timezone.utc)

        self.approve()

        source = self.get_source()

        after = datetime.now(timezone.utc)

        self.assertEqual(
            source.reviewed_by,
            self.admin_id,
        )

        self.assertTrue(
            source.robots_allowed
        )

        for field in [
            "reviewed_at",
            "permission_reviewed_at",
            "robots_checked_at",
        ]:

            timestamp = getattr(source, field)

            self.assertIsNotNone(timestamp)

            self.assertLessEqual(
                before,
                timestamp,
            )

            self.assertLessEqual(
                timestamp,
                after,
            )

        self.assertIn(
            "Simulated robots permission granted.",
            source.review_notes,
        )

    def test_approved_source_runtime_eligibility(self):

        self.approve()

        source = self.get_source()

        for operation in SourceOperation:

            with self.subTest(operation=operation):

                self.assertTrue(
                    is_source_permitted(
                        source,
                        operation,
                    )
                )

    # ---------------------------------------------
    # Administrator authorization
    # ---------------------------------------------

    def test_non_admin_cannot_approve(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                reviewed_by=self.parent_id
            )

        self.mock_robots.assert_not_called()

        self.assertEqual(
            self.get_source().verification_status,
            "pending",
        )

    def test_unverified_admin_cannot_approve(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                reviewed_by=self.unverified_id
            )

        self.mock_robots.assert_not_called()

    def test_missing_reviewer(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                reviewed_by=None
            )

        self.mock_robots.assert_not_called()

    def test_nonexistent_reviewer(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                reviewed_by=uuid.uuid4()
            )

        self.mock_robots.assert_not_called()

    def test_revoked_administrator_access(self):

        settings.ADMIN_EMAILS = ""

        with self.assertRaises(SourcePermissionError):

            self.approve()

        self.mock_robots.assert_not_called()

    def test_non_admin_cannot_reject(self):

        with self.assertRaises(SourcePermissionError):

            self.reject(
                reviewed_by=self.parent_id
            )

        self.assertEqual(
            self.get_source().verification_status,
            "pending",
        )

    # ---------------------------------------------
    # Permission validation
    # ---------------------------------------------

    def test_missing_license_blocks_approval(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                license_name=None
            )

        self.mock_robots.assert_not_called()

    def test_unknown_permission_blocks_approval(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                ai_processing_allowed=None
            )

        self.mock_robots.assert_not_called()

    def test_denied_permission_blocks_approval(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                commercial_use_allowed=False
            )

        self.mock_robots.assert_not_called()

    def test_invalid_permission_type(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                evidence_storage_allowed=1
            )

        self.mock_robots.assert_not_called()

    def test_invalid_policy_url(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                policy_url=(
                    "https://user:password@example.com/"
                )
            )

        self.mock_robots.assert_not_called()

    def test_missing_required_attribution(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                attribution_required=True,
                attribution_text=None,
            )

        self.mock_robots.assert_not_called()

    def test_expired_permission(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                permission_expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(days=1)
                )
            )

        self.mock_robots.assert_not_called()

    def test_invalid_source_url(self):

        self.mock_url.return_value = False
        self.mock_url.side_effect = None

        with self.assertRaises(SourcePermissionError):

            self.approve()

        self.mock_robots.assert_not_called()

    def test_missing_source(self):

        with self.assertRaisesRegex(
            ValueError,
            "Knowledge source not found",
        ):

            self.approve(
                source_id=uuid.uuid4()
            )

        self.mock_robots.assert_not_called()

    def test_invalid_review_decision(self):

        with self.assertRaises(SourcePermissionError):

            self.approve(
                decision="pending"
            )

        self.mock_robots.assert_not_called()

    # ---------------------------------------------
    # Robots verification and failure persistence
    # ---------------------------------------------

    def test_robots_denial_preserves_pending_status(self):

        self.mock_robots.return_value = (
            False,
            "Simulated robots denial.",
        )

        with self.assertRaises(SourcePermissionError):

            self.approve()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "pending",
        )

        self.assertFalse(
            source.robots_allowed
        )

        self.assertIsNotNone(
            source.robots_checked_at
        )

        self.assertEqual(
            source.reviewed_by,
            self.admin_id,
        )

        self.assertIn(
            "Simulated robots denial.",
            source.review_notes,
        )

        self.assertIsNone(
            source.ai_processing_allowed
        )

        self.assertIsNone(
            source.permission_reviewed_at
        )

    def test_robots_failure_revokes_existing_approval(self):

        self.approve()

        self.mock_robots.return_value = (
            False,
            "Simulated robots policy change.",
        )

        with self.assertRaises(SourcePermissionError):

            self.approve()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "pending",
        )

        self.assertFalse(
            is_source_permitted(
                source,
                SourceOperation.RETRIEVAL,
            )
        )

    def test_unexpected_robots_error_rolls_back(self):

        self.mock_robots.side_effect = RuntimeError(
            "Simulated unexpected failure."
        )

        with self.assertRaises(RuntimeError):

            self.approve()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "pending",
        )

        self.assertIsNone(
            source.permission_reviewed_at
        )

        self.assertIsNone(
            source.robots_checked_at
        )

    # ---------------------------------------------
    # Rejection and revocation
    # ---------------------------------------------

    def test_reject_pending_source(self):

        self.reject()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "rejected",
        )

        self.mock_robots.assert_not_called()

    def test_rejection_preserves_historical_permissions(self):

        self.approve()

        before = self.get_source()

        self.reject()

        after = self.get_source()

        self.assertEqual(
            after.verification_status,
            "rejected",
        )

        self.assertEqual(
            after.license_name,
            before.license_name,
        )

        self.assertEqual(
            after.permission_reviewed_at,
            before.permission_reviewed_at,
        )

        self.assertTrue(
            after.ai_processing_allowed
        )

    def test_revoked_source_blocks_all_operations(self):

        self.approve()

        self.reject()

        source = self.get_source()

        for operation in SourceOperation:

            with self.subTest(operation=operation):

                self.assertFalse(
                    is_source_permitted(
                        source,
                        operation,
                    )
                )

    def test_reapprove_rejected_source(self):

        self.reject()

        self.approve()

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "approved",
        )

    def test_rejection_without_notes(self):

        self.reject(
            review_notes=None
        )

        source = self.get_source()

        self.assertEqual(
            source.verification_status,
            "rejected",
        )

        self.assertTrue(
            source.review_notes.strip()
        )

    # ---------------------------------------------
    # Source listing
    # ---------------------------------------------

    def test_list_pending_sources(self):

        with TestSessionLocal() as db:

            sources = list_knowledge_sources(
                db,
                status="pending",
            )

            ids = {
                source.id
                for source in sources
            }

            self.assertIn(
                self.source_id,
                ids,
            )

    def test_list_approved_sources(self):

        self.approve()

        with TestSessionLocal() as db:

            sources = list_knowledge_sources(
                db,
                status="approved",
            )

            ids = {
                source.id
                for source in sources
            }

            self.assertIn(
                self.source_id,
                ids,
            )

    def test_invalid_listing_status(self):

        with TestSessionLocal() as db:

            with self.assertRaises(ValueError):

                list_knowledge_sources(
                    db,
                    status="invalid",
                )


if __name__ == "__main__":

    unittest.main(verbosity=2)
