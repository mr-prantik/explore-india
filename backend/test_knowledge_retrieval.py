
import unittest

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx

from app.services.knowledge_retrieval import (
    CONFIGURED_URLS,
    retrieve_approved_sources,
)


MODULE = "app.services.knowledge_retrieval"


class TestKnowledgeRetrieval(unittest.TestCase):

    def setUp(self):

        self.source_url = sorted(CONFIGURED_URLS)[0]

        now = datetime.now(timezone.utc)

        # Simulated approved source.
        # These declarations are for testing only.

        self.source = SimpleNamespace(
            id="test-source-001",
            publisher="Test Publisher",
            source_title="Test Knowledge Source",
            source_url=self.source_url,
            verification_status="approved",

            license_name="Simulated Test License",
            license_info="Simulated usage permissions.",
            policy_url="https://example.com/policy",

            automated_retrieval_allowed=True,
            ai_processing_allowed=True,
            evidence_storage_allowed=True,
            educational_adaptation_allowed=True,
            commercial_use_allowed=True,

            attribution_required=True,
            attribution_text="Test Publisher",

            permission_reviewed_at=(
                now - timedelta(days=1)
            ),

            permission_expires_at=(
                now + timedelta(days=30)
            ),

            robots_allowed=True,

            robots_checked_at=(
                now - timedelta(days=1)
            ),

            reviewed_at=(
                now - timedelta(days=1)
            ),

            review_notes=(
                "Simulated licensing review for testing."
            ),
        )

        # Mock the database session.

        self.db = MagicMock()

        self.query = (
            self.db.query.return_value
            .populate_existing.return_value
        )

        self.query.all.return_value = [
            self.source
        ]

        self.query.filter.return_value.all.return_value = [
            self.source
        ]

        # Track simulated HTTP requests.

        self.requests = []

        self.robots_status = 200

        self.robots_content = (
            "User-agent: *\n"
            "Allow: /\n"
        )

        self.page_status = 200

        self.page_content_type = "text/html"

        self.page_content = """
        <html>
            <head>
                <title>Test Knowledge Page</title>
            </head>
            <body>
                <article>
                    <p>
                        This is simulated educational content
                        used to test the knowledge retrieval
                        pipeline without accessing external
                        websites or modifying the database.
                    </p>
                </article>
            </body>
        </html>
        """

    # ---------------------------------------------
    # Test helpers
    # ---------------------------------------------

    def mock_handler(self, request):

        self.requests.append(
            str(request.url)
        )

        if request.url.path == "/robots.txt":

            return httpx.Response(
                self.robots_status,
                text=self.robots_content,
                headers={
                    "content-type": "text/plain"
                },
            )

        return httpx.Response(
            self.page_status,
            text=self.page_content,
            headers={
                "content-type": self.page_content_type
            },
        )

    def mock_client(self, url):

        return httpx.Client(
            transport=httpx.MockTransport(
                self.mock_handler
            ),
            follow_redirects=False,
            trust_env=False,
        )

    def retrieve(self):

        with patch(
            f"{MODULE}.create_safe_client",
            side_effect=self.mock_client,
        ) as mock_create_client:

            self.mock_create_client = mock_create_client

            return retrieve_approved_sources(
                self.db
            )

    def assert_permission_blocked(self):

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertNotIn(
            "page",
            results[0],
        )

        self.assertEqual(
            len(self.requests),
            0,
        )

        self.mock_create_client.assert_not_called()

        self.db.commit.assert_not_called()

    # ---------------------------------------------
    # Existing secure retrieval tests
    # ---------------------------------------------

    def test_pending_source_skipped(self):

        self.source.verification_status = "pending"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_pending_approval",
        )

        self.assertEqual(
            len(self.requests),
            0,
        )

        self.mock_create_client.assert_not_called()

    def test_rejected_source_skipped(self):

        self.source.verification_status = "rejected"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_pending_approval",
        )

        self.assertEqual(
            len(self.requests),
            0,
        )

        self.mock_create_client.assert_not_called()

    def test_unconfigured_source_skipped(self):

        self.source.source_url = "https://example.com/"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_not_configured",
        )

        self.assertEqual(
            len(self.requests),
            0,
        )

        self.mock_create_client.assert_not_called()

    def test_robots_disallowed(self):

        self.robots_content = (
            "User-agent: *\n"
            "Disallow: /\n"
        )

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_robots_policy",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

    def test_robots_forbidden(self):

        self.robots_status = 403

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_robots_policy",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

    def test_robots_size_limit(self):

        self.robots_content = "x" * 512_001

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_robots_policy",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

    def test_page_redirect_blocked(self):

        self.page_status = 302

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_redirect",
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

    def test_unsupported_content_type(self):

        self.page_content_type = "application/pdf"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_unsupported_content_type",
        )

    def test_page_size_limit(self):

        self.page_content = "x" * 2_000_001

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "retrieval_failed",
        )

        self.assertIn(
            "maximum allowed response size",
            results[0]["details"],
        )

    def test_successful_retrieval(self):

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "retrieved",
        )

        self.assertEqual(
            results[0]["page"]["page_title"],
            "Test Knowledge Page",
        )

        self.assertTrue(
            results[0]["page"]["extracted_text"]
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

        self.db.commit.assert_not_called()

    # ---------------------------------------------
    # Retrieval permission enforcement
    # ---------------------------------------------

    def test_denied_retrieval_permission(self):

        self.source.automated_retrieval_allowed = False

        self.assert_permission_blocked()

    def test_unknown_retrieval_permission(self):

        self.source.automated_retrieval_allowed = None

        self.assert_permission_blocked()

    def test_invalid_retrieval_permission_type(self):

        self.source.automated_retrieval_allowed = 1

        self.assert_permission_blocked()

    def test_missing_retrieval_permission_attribute(self):

        del self.source.automated_retrieval_allowed

        self.assert_permission_blocked()

    def test_expired_source_permissions(self):

        self.source.permission_expires_at = (
            datetime.now(timezone.utc)
            - timedelta(days=1)
        )

        self.assert_permission_blocked()

    def test_missing_license_name(self):

        self.source.license_name = None

        self.assert_permission_blocked()

    def test_missing_license_information(self):

        self.source.license_info = None

        self.assert_permission_blocked()

    def test_missing_policy_url(self):

        self.source.policy_url = None

        self.assert_permission_blocked()

    def test_invalid_policy_url(self):

        self.source.policy_url = (
            "http://example.com/policy"
        )

        self.assert_permission_blocked()

    def test_unknown_attribution_requirement(self):

        self.source.attribution_required = None

        self.assert_permission_blocked()

    def test_missing_required_attribution(self):

        self.source.attribution_required = True

        self.source.attribution_text = None

        self.assert_permission_blocked()

    def test_missing_permission_review_timestamp(self):

        self.source.permission_reviewed_at = None

        self.assert_permission_blocked()

    def test_missing_administrator_review_timestamp(self):

        self.source.reviewed_at = None

        self.assert_permission_blocked()

    def test_missing_review_notes(self):

        self.source.review_notes = None

        self.assert_permission_blocked()

    def test_stored_robots_permission_denied(self):

        self.source.robots_allowed = False

        self.assert_permission_blocked()

    def test_stored_robots_permission_unknown(self):

        self.source.robots_allowed = None

        self.assert_permission_blocked()

    def test_no_fixed_permission_expiration(self):

        self.source.permission_expires_at = None

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "retrieved",
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

    def test_retrieval_stage_isolation(self):

        # Retrieval permission does not automatically
        # grant permission for downstream operations.

        self.source.ai_processing_allowed = False

        self.source.evidence_storage_allowed = False

        self.source.educational_adaptation_allowed = False

        self.source.commercial_use_allowed = False

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "retrieved",
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

    # ---------------------------------------------
    # Permission changes during retrieval
    # ---------------------------------------------

    def test_revocation_after_robots_check(self):

        def refresh_source(source):

            if len(self.requests) == 1:

                source.verification_status = "rejected"

        self.db.refresh.side_effect = refresh_source

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

        self.assertNotIn(
            "page",
            results[0],
        )

        self.mock_create_client.assert_called_once()

    def test_permission_expiration_after_robots_check(self):

        def refresh_source(source):

            if len(self.requests) == 1:

                source.permission_expires_at = (
                    datetime.now(timezone.utc)
                    - timedelta(seconds=1)
                )

        self.db.refresh.side_effect = refresh_source

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

        self.assertNotIn(
            "page",
            results[0],
        )

    def test_revocation_during_page_retrieval(self):

        def refresh_source(source):

            if len(self.requests) == 2:

                source.verification_status = "rejected"

        self.db.refresh.side_effect = refresh_source

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

        self.assertNotIn(
            "page",
            results[0],
        )

    def test_permission_denied_during_page_retrieval(self):

        def refresh_source(source):

            if len(self.requests) == 2:

                source.automated_retrieval_allowed = False

        self.db.refresh.side_effect = refresh_source

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertEqual(
            len(self.requests),
            2,
        )

        self.assertNotIn(
            "page",
            results[0],
        )

    def test_source_url_changed_during_retrieval(self):

        def refresh_source(source):

            if len(self.requests) == 1:

                source.source_url = (
                    "https://example.com/changed-source"
                )

        self.db.refresh.side_effect = refresh_source

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_source_permissions",
        )

        self.assertEqual(
            len(self.requests),
            1,
        )

        self.assertNotIn(
            "page",
            results[0],
        )

    def test_successful_retrieval_refreshes_permissions(self):

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "retrieved",
        )

        self.assertEqual(
            self.db.refresh.call_count,
            3,
        )

        self.assertEqual(
            self.mock_create_client.call_count,
            2,
        )

        self.db.commit.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
