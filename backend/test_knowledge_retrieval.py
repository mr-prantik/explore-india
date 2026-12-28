
import unittest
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

        self.source = SimpleNamespace(
            id="test-source-001",
            publisher="Test Publisher",
            source_title="Test Knowledge Source",
            source_url=self.source_url,
            verification_status="approved",
        )

        self.db = MagicMock()

        self.db.query.return_value.all.return_value = [
            self.source
        ]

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

    def mock_handler(self, request):
        self.requests.append(str(request.url))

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
        ):
            return retrieve_approved_sources(self.db)

    def test_pending_source_skipped(self):
        self.source.verification_status = "pending"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_pending_approval",
        )

        self.assertEqual(len(self.requests), 0)

    def test_rejected_source_skipped(self):
        self.source.verification_status = "rejected"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_pending_approval",
        )

        self.assertEqual(len(self.requests), 0)

    def test_unconfigured_source_skipped(self):
        self.source.source_url = "https://example.com/"

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_not_configured",
        )

        self.assertEqual(len(self.requests), 0)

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

        self.assertEqual(len(self.requests), 1)

    def test_robots_forbidden(self):
        self.robots_status = 403

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_robots_policy",
        )

        self.assertEqual(len(self.requests), 1)

    def test_robots_size_limit(self):
        self.robots_content = "x" * 512_001

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_robots_policy",
        )

        self.assertEqual(len(self.requests), 1)

    def test_page_redirect_blocked(self):
        self.page_status = 302

        results = self.retrieve()

        self.assertEqual(
            results[0]["status"],
            "skipped_redirect",
        )

        self.assertEqual(len(self.requests), 2)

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

        self.assertEqual(len(self.requests), 2)

        self.db.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
