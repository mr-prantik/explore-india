import unittest
import uuid

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.schemas.admin_storybook import (
    StorybookReadinessResponse,
    StorybookIntegrityResponse,
)

from app.services.storybook_query import (
    StorybookVersionQueryNotFoundError,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.services.storybook_integrity import (
    StorybookIntegrityError,
)

from app.services.admin_storybook_diagnostics import (
    normalize_validation_issues,
    is_valid_fingerprint_format,
    get_storybook_readiness_report,
    get_storybook_integrity_report,
)


MODULE = (
    "app.services.admin_storybook_diagnostics"
)


# ======================================================
# DIAGNOSTIC HELPER TESTS
# ======================================================


class TestStorybookDiagnosticHelpers(
    unittest.TestCase
):

    def test_valid_fingerprint_format(self):

        self.assertTrue(
            is_valid_fingerprint_format(
                "a" * 64
            )
        )

        self.assertTrue(
            is_valid_fingerprint_format(
                "0123456789abcdef" * 4
            )
        )

    def test_invalid_fingerprint_formats(self):

        invalid_values = [
            None,
            "",
            "abc",
            "a" * 63,
            "a" * 65,
            "z" * 64,
            "A" * 64,
            " " * 64,
            123,
        ]

        for value in invalid_values:

            with self.subTest(
                value=value
            ):

                self.assertFalse(
                    is_valid_fingerprint_format(
                        value
                    )
                )

    def test_normalize_string_issues(self):

        issues = [
            "Missing illustration.",
            "Source permission expired.",
        ]

        self.assertEqual(
            normalize_validation_issues(
                issues
            ),
            issues,
        )

    def test_normalize_issue_objects(self):

        issues = [
            SimpleNamespace(
                message="Invalid page length."
            ),

            SimpleNamespace(
                message="Missing supporting fact."
            ),
        ]

        self.assertEqual(
            normalize_validation_issues(
                issues
            ),
            [
                "Invalid page length.",
                "Missing supporting fact.",
            ],
        )

    def test_normalize_whitespace_issues(self):

        issues = [
            "   Invalid activity.   ",
            "",
            "   ",
        ]

        self.assertEqual(
            normalize_validation_issues(
                issues
            ),
            [
                "Invalid activity."
            ],
        )

    def test_normalize_empty_issue_list(self):

        self.assertEqual(
            normalize_validation_issues([]),
            [],
        )


# ======================================================
# SHARED DIAGNOSTIC FIXTURE
# ======================================================


class StorybookDiagnosticFixture:

    def setUp(self):

        self.db = MagicMock()

        self.now = datetime.now(
            timezone.utc
        )

        self.storybook_id = uuid.uuid4()

        self.version_id = uuid.uuid4()

        self.fact_ids = [
            uuid.uuid4(),
            uuid.uuid4(),
        ]

        self.source_ids = [
            uuid.uuid4()
        ]

        self.version = SimpleNamespace(
            id=self.version_id,

            storybook_id=self.storybook_id,

            age_band="4-6",

            language_code="en",

            status="draft",

            approved_content_fingerprint=None,
        )

        self.lookup_patch = patch(
            f"{MODULE}.get_storybook_version",

            return_value=self.version,
        )

        self.mock_lookup = (
            self.lookup_patch.start()
        )

        self.addCleanup(
            self.lookup_patch.stop
        )


# ======================================================
# READINESS REPORT TESTS
# ======================================================


class TestAdminStorybookReadiness(
    StorybookDiagnosticFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.validation_report = SimpleNamespace(
            is_valid=True,

            issues=(),

            page_count=4,

            activity_count=2,

            page_word_counts=(
                15,
                18,
                14,
                20,
            ),

            distinct_fact_count=2,

            requires_human_review=True,
        )

        self.readiness_result = SimpleNamespace(
            storybook_id=self.storybook_id,

            story_version_id=self.version_id,

            age_band="4-6",

            language_code="en",

            fact_ids=tuple(
                self.fact_ids
            ),

            source_ids=tuple(
                self.source_ids
            ),

            validation_report=(
                self.validation_report
            ),

            checked_at=self.now,
        )

        self.readiness_patch = patch(
            f"{MODULE}.validate_storybook_readiness",

            return_value=self.readiness_result,
        )

        self.mock_readiness = (
            self.readiness_patch.start()
        )

        self.addCleanup(
            self.readiness_patch.stop
        )

    def report(
        self,
        require_illustrations=False,
    ):

        return get_storybook_readiness_report(
            db=self.db,

            story_version_id=self.version_id,

            require_illustrations=(
                require_illustrations
            ),
        )

    # --------------------------------------------------
    # Successful readiness reports
    # --------------------------------------------------

    def test_successful_readiness_report(self):

        result = self.report()

        self.assertTrue(
            result["is_ready"]
        )

        self.assertEqual(
            result["issues"],
            [],
        )

        self.assertEqual(
            result["story_version_id"],
            self.version_id,
        )

        self.assertEqual(
            result["storybook_id"],
            self.storybook_id,
        )

    def test_readiness_statistics_preserved(self):

        result = self.report()

        self.assertEqual(
            result["page_count"],
            4,
        )

        self.assertEqual(
            result["activity_count"],
            2,
        )

        self.assertEqual(
            result["page_word_counts"],
            [15, 18, 14, 20],
        )

        self.assertEqual(
            result["distinct_fact_count"],
            2,
        )

    def test_readiness_dependency_ids_preserved(self):

        result = self.report()

        self.assertEqual(
            result["fact_ids"],
            self.fact_ids,
        )

        self.assertEqual(
            result["source_ids"],
            self.source_ids,
        )

    def test_readiness_timestamp_preserved(self):

        result = self.report()

        self.assertEqual(
            result["checked_at"],
            self.now,
        )

    def test_readiness_requires_human_review(self):

        result = self.report()

        self.assertTrue(
            result["requires_human_review"]
        )

    def test_readiness_response_schema_compatible(
        self,
    ):

        result = self.report()

        response = (
            StorybookReadinessResponse
            .model_validate(result)
        )

        self.assertTrue(
            response.is_ready
        )

        self.assertEqual(
            response.story_version_id,
            self.version_id,
        )

    # --------------------------------------------------
    # Illustration requirements
    # --------------------------------------------------

    def test_illustrations_optional_by_default(self):

        result = get_storybook_readiness_report(
            db=self.db,

            story_version_id=self.version_id,
        )

        self.assertFalse(
            result["require_illustrations"]
        )

        self.mock_readiness.assert_called_once_with(
            db=self.db,

            story_version_id=self.version_id,

            require_illustrations=False,
        )

    def test_illustrations_required(self):

        result = self.report(
            require_illustrations=True,
        )

        self.assertTrue(
            result["require_illustrations"]
        )

        self.mock_readiness.assert_called_once_with(
            db=self.db,

            story_version_id=self.version_id,

            require_illustrations=True,
        )

    def test_missing_illustrations_reported(self):

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Required illustration is missing."
            )
        )

        result = self.report(
            require_illustrations=True,
        )

        self.assertFalse(
            result["is_ready"]
        )

        self.assertTrue(
            result["require_illustrations"]
        )

        self.assertIn(
            "Required illustration is missing.",
            result["issues"],
        )

    # --------------------------------------------------
    # Readiness failures
    # --------------------------------------------------

    def test_revoked_source_reported(self):

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Knowledge source is no longer approved."
            )
        )

        result = self.report()

        self.assertFalse(
            result["is_ready"]
        )

        self.assertIn(
            "Knowledge source is no longer approved.",
            result["issues"],
        )

    def test_expired_source_permissions_reported(
        self,
    ):

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Source usage permissions have expired."
            )
        )

        result = self.report()

        self.assertFalse(
            result["is_ready"]
        )

        self.assertIn(
            "Source usage permissions have expired.",
            result["issues"],
        )

    def test_early_failure_has_no_invented_statistics(
        self,
    ):

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Supporting knowledge is unavailable."
            )
        )

        result = self.report()

        self.assertIsNone(
            result["page_count"]
        )

        self.assertIsNone(
            result["activity_count"]
        )

        self.assertIsNone(
            result["distinct_fact_count"]
        )

        self.assertEqual(
            result["page_word_counts"],
            [],
        )

        self.assertEqual(
            result["fact_ids"],
            [],
        )

        self.assertEqual(
            result["source_ids"],
            [],
        )

    def test_structured_validation_failure(self):

        self.validation_report.is_valid = False

        self.validation_report.issues = (
            "Page exceeds the age-specific word limit.",
            "Activity references an invalid fact.",
        )

        self.mock_readiness.side_effect = (
            StorybookValidationError(
                self.validation_report
            )
        )

        result = self.report()

        self.assertFalse(
            result["is_ready"]
        )

        self.assertEqual(
            len(result["issues"]),
            2,
        )

        self.assertEqual(
            result["page_count"],
            4,
        )

        self.assertEqual(
            result["activity_count"],
            2,
        )

    def test_validation_failure_without_issues(self):

        self.validation_report.is_valid = False

        self.validation_report.issues = ()

        self.mock_readiness.side_effect = (
            StorybookValidationError(
                self.validation_report
            )
        )

        result = self.report()

        self.assertFalse(
            result["is_ready"]
        )

        self.assertEqual(
            result["issues"],
            [
                "Storybook content failed validation."
            ],
        )

    # --------------------------------------------------
    # Missing records and unexpected errors
    # --------------------------------------------------

    def test_readiness_missing_version(self):

        self.mock_lookup.side_effect = (
            StorybookVersionQueryNotFoundError(
                "Storybook version not found."
            )
        )

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            self.report()

        self.mock_readiness.assert_not_called()

    def test_readiness_unexpected_error_propagates(
        self,
    ):

        self.mock_readiness.side_effect = (
            RuntimeError(
                "Unexpected database error."
            )
        )

        with self.assertRaises(RuntimeError):

            self.report()

    def test_readiness_is_read_only(self):

        self.report()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.flush.assert_not_called()


# ======================================================
# CONTENT INTEGRITY REPORT TESTS
# ======================================================


class TestAdminStorybookIntegrity(
    StorybookDiagnosticFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.current_fingerprint = (
            "a" * 64
        )

        self.fingerprint_patch = patch(
            f"{MODULE}.generate_storybook_content_fingerprint",

            return_value=(
                self.current_fingerprint
            ),
        )

        self.mock_fingerprint = (
            self.fingerprint_patch.start()
        )

        self.addCleanup(
            self.fingerprint_patch.stop
        )

    def report(self):

        return get_storybook_integrity_report(
            db=self.db,

            story_version_id=self.version_id,
        )

    # --------------------------------------------------
    # Successful integrity verification
    # --------------------------------------------------

    def test_matching_fingerprints(self):

        self.version.status = "approved"

        self.version.approved_content_fingerprint = (
            self.current_fingerprint
        )

        result = self.report()

        self.assertTrue(
            result["fingerprint_matches"]
        )

        self.assertEqual(
            result["integrity_status"],
            "verified",
        )

        self.assertEqual(
            result["approved_content_fingerprint"],

            result["current_content_fingerprint"],
        )

    def test_integrity_response_schema_compatible(
        self,
    ):

        self.version.status = "approved"

        self.version.approved_content_fingerprint = (
            self.current_fingerprint
        )

        result = self.report()

        response = (
            StorybookIntegrityResponse
            .model_validate(result)
        )

        self.assertEqual(
            response.integrity_status,
            "verified",
        )

    def test_current_fingerprint_calculated_once(
        self,
    ):

        self.report()

        self.mock_fingerprint.assert_called_once_with(
            db=self.db,

            story_version_id=self.version_id,
        )

    # --------------------------------------------------
    # Missing approval
    # --------------------------------------------------

    def test_missing_approval_fingerprint(self):

        result = self.report()

        self.assertFalse(
            result["fingerprint_matches"]
        )

        self.assertEqual(
            result["integrity_status"],
            "missing_approval",
        )

        self.assertIsNone(
            result["approved_content_fingerprint"]
        )

        self.assertEqual(
            result["current_content_fingerprint"],
            self.current_fingerprint,
        )

    # --------------------------------------------------
    # Changed storybook content
    # --------------------------------------------------

    def test_fingerprint_mismatch(self):

        self.version.status = "approved"

        self.version.approved_content_fingerprint = (
            "b" * 64
        )

        result = self.report()

        self.assertFalse(
            result["fingerprint_matches"]
        )

        self.assertEqual(
            result["integrity_status"],
            "mismatch",
        )

        self.assertIn(
            "changed after administrator approval",
            result["message"],
        )

    # --------------------------------------------------
    # Invalid fingerprint metadata
    # --------------------------------------------------

    def test_invalid_stored_fingerprints(self):

        invalid_fingerprints = [
            "",
            "abc",
            "z" * 64,
            "A" * 64,
            "a" * 65,
        ]

        for fingerprint in invalid_fingerprints:

            with self.subTest(
                fingerprint=fingerprint
            ):

                self.version.status = "approved"

                self.version.approved_content_fingerprint = (
                    fingerprint
                )

                result = self.report()

                self.assertFalse(
                    result["fingerprint_matches"]
                )

                self.assertEqual(
                    result["integrity_status"],
                    "invalid_content",
                )

    def test_content_fingerprinting_failure(self):

        self.mock_fingerprint.side_effect = (
            StorybookIntegrityError(
                "Storybook content cannot be serialized."
            )
        )

        result = self.report()

        self.assertFalse(
            result["fingerprint_matches"]
        )

        self.assertEqual(
            result["integrity_status"],
            "invalid_content",
        )

        self.assertIsNone(
            result["current_content_fingerprint"]
        )

        self.assertIn(
            "cannot be serialized",
            result["message"],
        )

    # --------------------------------------------------
    # Lifecycle metadata
    # --------------------------------------------------

    def test_published_version_integrity(self):

        self.version.status = "published"

        self.version.approved_content_fingerprint = (
            self.current_fingerprint
        )

        result = self.report()

        self.assertEqual(
            result["status"],
            "published",
        )

        self.assertTrue(
            result["fingerprint_matches"]
        )

    def test_withdrawn_version_integrity(self):

        self.version.status = "withdrawn"

        self.version.approved_content_fingerprint = (
            self.current_fingerprint
        )

        result = self.report()

        self.assertEqual(
            result["status"],
            "withdrawn",
        )

        self.assertEqual(
            result["integrity_status"],
            "verified",
        )

        # Content integrity does not mean that
        # a withdrawn version is available
        # for reading or republication.

    def test_integrity_timestamp_timezone_aware(self):

        result = self.report()

        checked_at = result["checked_at"]

        self.assertIsNotNone(
            checked_at.utcoffset()
        )

    # --------------------------------------------------
    # Missing records and unexpected failures
    # --------------------------------------------------

    def test_integrity_missing_storybook_version(
        self,
    ):

        self.mock_lookup.side_effect = (
            StorybookVersionQueryNotFoundError(
                "Storybook version not found."
            )
        )

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            self.report()

        self.mock_fingerprint.assert_not_called()

    def test_integrity_unexpected_error_propagates(
        self,
    ):

        self.mock_fingerprint.side_effect = (
            RuntimeError(
                "Unexpected database failure."
            )
        )

        with self.assertRaises(RuntimeError):

            self.report()

    def test_integrity_is_read_only(self):

        self.report()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.flush.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)