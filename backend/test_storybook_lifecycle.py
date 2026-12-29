import unittest
import uuid

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import storybook_lifecycle as lifecycle

from app.services.storybook_lifecycle import (
    StorybookLifecycleError,
    StorybookAdministratorError,
    StorybookVersionNotFoundError,
    VALID_TRANSITIONS,
    require_administrator,
    normalize_review_notes,
    normalize_withdrawal_reason,
    validate_status_transition,
    refresh_storybook_status,
    withdraw_previous_published_version,
    submit_storybook_for_review,
    review_storybook_version,
    publish_storybook_version,
    withdraw_storybook_version,
    perform_storybook_transition,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
)

from app.services.storybook_integrity import (
    StorybookIntegrityError,
)


MODULE = "app.services.storybook_lifecycle"


# ======================================================
# STATUS TRANSITION TESTS
# ======================================================


class TestStorybookStatusTransitions(unittest.TestCase):

    def test_valid_transitions(self):

        for operation, statuses in VALID_TRANSITIONS.items():

            with self.subTest(operation=operation):

                current_status, expected_status = statuses

                self.assertEqual(
                    validate_status_transition(
                        current_status,
                        operation,
                    ),
                    expected_status,
                )

    def test_all_invalid_transitions(self):

        statuses = {
            "draft",
            "pending_review",
            "approved",
            "rejected",
            "published",
            "withdrawn",
        }

        for operation, transition in VALID_TRANSITIONS.items():

            required_status, _ = transition

            for status in statuses - {required_status}:

                with self.subTest(
                    operation=operation,
                    status=status,
                ):

                    with self.assertRaises(
                        StorybookLifecycleError
                    ):

                        validate_status_transition(
                            status,
                            operation,
                        )

    def test_unsupported_operation(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            validate_status_transition(
                "draft",
                "delete",
            )

    def test_unknown_current_status(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            validate_status_transition(
                "unknown",
                "submit",
            )


# ======================================================
# ADMINISTRATOR AUTHORIZATION TESTS
# ======================================================


class TestStorybookAdministrator(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.administrator_id = uuid.uuid4()

        self.administrator = SimpleNamespace(
            id=self.administrator_id,
            email="admin@example.com",
            is_verified=True,
        )

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = (
                self.administrator
            )

        self.settings_patch = patch(
            f"{MODULE}.settings",
            SimpleNamespace(
                ADMIN_EMAILS="admin@example.com"
            ),
        )

        self.mock_settings = (
            self.settings_patch.start()
        )

        self.addCleanup(
            self.settings_patch.stop
        )

    def test_verified_administrator_allowed(self):

        administrator = require_administrator(
            self.db,
            self.administrator_id,
        )

        self.assertEqual(
            administrator.id,
            self.administrator_id,
        )

    def test_nonexistent_account_blocked(self):

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = None

        with self.assertRaises(
            StorybookAdministratorError
        ):

            require_administrator(
                self.db,
                self.administrator_id,
            )

    def test_unverified_administrator_blocked(self):

        self.administrator.is_verified = False

        with self.assertRaises(
            StorybookAdministratorError
        ):

            require_administrator(
                self.db,
                self.administrator_id,
            )

    def test_non_admin_blocked(self):

        self.administrator.email = (
            "parent@example.com"
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            require_administrator(
                self.db,
                self.administrator_id,
            )

    def test_case_insensitive_admin_email(self):

        self.administrator.email = (
            "ADMIN@EXAMPLE.COM"
        )

        administrator = require_administrator(
            self.db,
            self.administrator_id,
        )

        self.assertEqual(
            administrator.id,
            self.administrator_id,
        )

    def test_multiple_administrator_emails(self):

        self.mock_settings.ADMIN_EMAILS = (
            "first@example.com, "
            "admin@example.com, "
            "third@example.com"
        )

        administrator = require_administrator(
            self.db,
            self.administrator_id,
        )

        self.assertEqual(
            administrator.id,
            self.administrator_id,
        )

    def test_empty_administrator_allowlist(self):

        self.mock_settings.ADMIN_EMAILS = ""

        with self.assertRaises(
            StorybookAdministratorError
        ):

            require_administrator(
                self.db,
                self.administrator_id,
            )

    def test_revoked_administrator_access(self):

        require_administrator(
            self.db,
            self.administrator_id,
        )

        self.mock_settings.ADMIN_EMAILS = (
            "another-admin@example.com"
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            require_administrator(
                self.db,
                self.administrator_id,
            )


# ======================================================
# DOCUMENTATION VALIDATION TESTS
# ======================================================


class TestStorybookLifecycleDocumentation(
    unittest.TestCase
):

    def test_valid_review_notes(self):

        notes = (
            "Reviewed for factual accuracy "
            "and age-appropriate learning."
        )

        self.assertEqual(
            normalize_review_notes(notes),
            notes,
        )

    def test_review_notes_are_trimmed(self):

        self.assertEqual(
            normalize_review_notes(
                "   Verified educational content.   "
            ),
            "Verified educational content.",
        )

    def test_invalid_review_notes(self):

        invalid_values = [
            None,
            "",
            "   ",
            "Short",
            123,
            "x" * 5001,
        ]

        for value in invalid_values:

            with self.subTest(value_type=type(value)):

                with self.assertRaises(
                    StorybookLifecycleError
                ):

                    normalize_review_notes(value)

    def test_review_notes_length_boundaries(self):

        for length in (10, 5000):

            with self.subTest(length=length):

                self.assertEqual(
                    len(
                        normalize_review_notes(
                            "x" * length
                        )
                    ),
                    length,
                )

    def test_valid_withdrawal_reason(self):

        reason = (
            "Withdrawn following changes "
            "to source permissions."
        )

        self.assertEqual(
            normalize_withdrawal_reason(reason),
            reason,
        )

    def test_withdrawal_reason_is_trimmed(self):

        self.assertEqual(
            normalize_withdrawal_reason(
                "   Source permission revoked.   "
            ),
            "Source permission revoked.",
        )

    def test_invalid_withdrawal_reasons(self):

        invalid_values = [
            None,
            "",
            "   ",
            "Short",
            123,
            "x" * 5001,
        ]

        for value in invalid_values:

            with self.subTest(value_type=type(value)):

                with self.assertRaises(
                    StorybookLifecycleError
                ):

                    normalize_withdrawal_reason(value)

    def test_withdrawal_reason_length_boundaries(self):

        for length in (10, 5000):

            with self.subTest(length=length):

                self.assertEqual(
                    len(
                        normalize_withdrawal_reason(
                            "x" * length
                        )
                    ),
                    length,
                )


# ======================================================
# LIFECYCLE SERVICE TESTS
# ======================================================


class TestStorybookLifecycleService(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.administrator_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()

        self.version_id = uuid.uuid4()

        self.administrator = SimpleNamespace(
            id=self.administrator_id,
            email="admin@example.com",
            is_verified=True,
        )

        self.storybook = SimpleNamespace(
            id=self.storybook_id,
            status="draft",
        )

        self.version = SimpleNamespace(
            id=self.version_id,
            storybook_id=self.storybook_id,
            version_number=1,
            age_band="4-6",
            language_code="en",
            status="draft",
            submitted_at=None,
            reviewed_by=None,
            reviewed_at=None,
            review_notes=None,
            approved_content_fingerprint=None,
            published_by=None,
            published_at=None,
            withdrawn_by=None,
            withdrawn_at=None,
            withdrawal_reason=None,
        )

        self.review_notes = (
            "Verified factual accuracy, source evidence "
            "and child-appropriate educational content."
        )

        self.withdrawal_reason = (
            "Source usage permission has been revoked."
        )

        self.admin_patch = patch(
            f"{MODULE}.require_administrator",
            return_value=self.administrator,
        )

        self.mock_admin = self.admin_patch.start()

        self.addCleanup(
            self.admin_patch.stop
        )

        self.lock_patch = patch(
            f"{MODULE}.lock_storybook_version",
            return_value=(
                self.storybook,
                self.version,
            ),
        )

        self.mock_lock = self.lock_patch.start()

        self.addCleanup(
            self.lock_patch.stop
        )

        self.readiness_patch = patch(
            f"{MODULE}.validate_storybook_readiness",
        )

        self.mock_readiness = (
            self.readiness_patch.start()
        )

        self.addCleanup(
            self.readiness_patch.stop
        )

        self.fingerprint_patch = patch(
            f"{MODULE}.generate_storybook_content_fingerprint",
            return_value="a" * 64,
        )

        self.mock_fingerprint = (
            self.fingerprint_patch.start()
        )

        self.addCleanup(
            self.fingerprint_patch.stop
        )

        self.integrity_patch = patch(
            f"{MODULE}.validate_approved_content_fingerprint",
            return_value="a" * 64,
        )

        self.mock_integrity = (
            self.integrity_patch.start()
        )

        self.addCleanup(
            self.integrity_patch.stop
        )

        self.replacement_patch = patch(
            f"{MODULE}.withdraw_previous_published_version",
            return_value=None,
        )

        self.mock_replacement = (
            self.replacement_patch.start()
        )

        self.addCleanup(
            self.replacement_patch.stop
        )

        self.refresh_patch = patch(
            f"{MODULE}.refresh_storybook_status",
            side_effect=self.refresh_status,
        )

        self.mock_refresh = (
            self.refresh_patch.start()
        )

        self.addCleanup(
            self.refresh_patch.stop
        )

    def refresh_status(self, db, storybook):

        # Simulate parent status for this isolated
        # single-version fixture.

        storybook.status = (
            "published"
            if self.version.status == "published"
            else "draft"
        )

    def submit(self):

        return submit_storybook_for_review(
            db=self.db,
            story_version_id=self.version_id,
            administrator_id=self.administrator_id,
        )

    def approve(self):

        return review_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
            administrator_id=self.administrator_id,
            decision="approved",
            review_notes=self.review_notes,
        )

    def reject(self):

        return review_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
            administrator_id=self.administrator_id,
            decision="rejected",
            review_notes=self.review_notes,
        )

    def publish(self):

        return publish_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
            administrator_id=self.administrator_id,
        )

    def withdraw(self):

        return withdraw_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
            administrator_id=self.administrator_id,
            withdrawal_reason=self.withdrawal_reason,
        )

    # --------------------------------------------------
    # Submission
    # --------------------------------------------------

    def test_submit_draft(self):

        result = self.submit()

        self.assertEqual(
            result["previous_status"],
            "draft",
        )

        self.assertEqual(
            result["status"],
            "pending_review",
        )

        self.assertEqual(
            self.version.status,
            "pending_review",
        )

        self.db.commit.assert_called_once()

    def test_submission_timestamp(self):

        self.submit()

        self.assertIsInstance(
            self.version.submitted_at,
            datetime,
        )

        self.assertIsNotNone(
            self.version.submitted_at.utcoffset()
        )

        self.assertLessEqual(
            self.version.submitted_at,
            datetime.now(timezone.utc),
        )

    def test_submission_requires_readiness(self):

        self.submit()

        self.mock_readiness.assert_called_once_with(
            db=self.db,
            story_version_id=self.version_id,
            require_illustrations=False,
        )

    def test_submission_readiness_failure(self):

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Storybook is not ready."
            )
        )

        with self.assertRaises(
            StorybookReadinessError
        ):

            self.submit()

        self.assertEqual(
            self.version.status,
            "draft",
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    # --------------------------------------------------
    # Approval
    # --------------------------------------------------

    def test_approve_pending_version(self):

        self.version.status = "pending_review"

        result = self.approve()

        self.assertEqual(
            result["status"],
            "approved",
        )

        self.assertEqual(
            self.version.status,
            "approved",
        )

        self.db.commit.assert_called_once()

    def test_approval_records_audit_fields(self):

        self.version.status = "pending_review"

        self.approve()

        self.assertEqual(
            self.version.reviewed_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            self.version.reviewed_at
        )

        self.assertEqual(
            self.version.review_notes,
            self.review_notes,
        )

    def test_approval_requires_illustrations(self):

        self.version.status = "pending_review"

        self.approve()

        self.mock_readiness.assert_called_once_with(
            db=self.db,
            story_version_id=self.version_id,
            require_illustrations=True,
        )

    def test_approval_readiness_failure(self):

        self.version.status = "pending_review"

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Knowledge source permission revoked."
            )
        )

        with self.assertRaises(
            StorybookReadinessError
        ):

            self.approve()

        self.assertEqual(
            self.version.status,
            "pending_review",
        )

        self.assertIsNone(
            self.version.reviewed_at
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_draft_cannot_be_directly_approved(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.approve()

        self.mock_readiness.assert_not_called()

        self.db.commit.assert_not_called()

    def test_approval_does_not_publish(self):

        self.version.status = "pending_review"

        self.approve()

        self.assertEqual(
            self.version.status,
            "approved",
        )

        self.assertIsNone(
            self.version.published_at
        )

        self.assertIsNone(
            self.version.published_by
        )

        self.mock_replacement.assert_not_called()

    # --------------------------------------------------
    # Rejection
    # --------------------------------------------------

    def test_reject_pending_version(self):

        self.version.status = "pending_review"

        result = self.reject()

        self.assertEqual(
            result["status"],
            "rejected",
        )

        self.assertEqual(
            self.version.reviewed_by,
            self.administrator_id,
        )

        self.assertEqual(
            self.version.review_notes,
            self.review_notes,
        )

        self.db.commit.assert_called_once()

    def test_rejection_does_not_require_readiness(self):

        self.version.status = "pending_review"

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Source no longer approved."
            )
        )

        result = self.reject()

        self.assertEqual(
            result["status"],
            "rejected",
        )

        self.mock_readiness.assert_not_called()

    def test_rejected_version_cannot_publish(self):

        self.version.status = "rejected"

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish()

        self.db.commit.assert_not_called()

    def test_invalid_review_decision(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            review_storybook_version(
                db=self.db,
                story_version_id=self.version_id,
                administrator_id=self.administrator_id,
                decision="published",
                review_notes=self.review_notes,
            )

        self.mock_admin.assert_not_called()

        self.db.commit.assert_not_called()

    # --------------------------------------------------
    # Publication
    # --------------------------------------------------

    def test_publish_approved_version(self):

        self.version.status = "approved"

        result = self.publish()

        self.assertEqual(
            result["status"],
            "published",
        )

        self.assertEqual(
            result["storybook_status"],
            "published",
        )

        self.db.commit.assert_called_once()

    def test_publication_requires_readiness(self):

        self.version.status = "approved"

        self.publish()

        self.mock_readiness.assert_called_once_with(
            db=self.db,
            story_version_id=self.version_id,
            require_illustrations=True,
        )

    def test_publication_records_audit_fields(self):

        self.version.status = "approved"

        self.publish()

        self.assertEqual(
            self.version.published_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            self.version.published_at
        )

    def test_publication_preserves_review_audit(self):

        self.version.status = "approved"

        reviewer_id = uuid.uuid4()

        reviewed_at = datetime.now(timezone.utc)

        self.version.reviewed_by = reviewer_id

        self.version.reviewed_at = reviewed_at

        self.version.review_notes = self.review_notes

        self.publish()

        self.assertEqual(
            self.version.reviewed_by,
            reviewer_id,
        )

        self.assertEqual(
            self.version.reviewed_at,
            reviewed_at,
        )

        self.assertEqual(
            self.version.review_notes,
            self.review_notes,
        )

    def test_draft_cannot_publish(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish()

        self.mock_readiness.assert_not_called()

        self.mock_replacement.assert_not_called()

        self.db.commit.assert_not_called()

    def test_pending_version_cannot_publish(self):

        self.version.status = "pending_review"

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish()

        self.db.commit.assert_not_called()

    def test_publication_readiness_failure(self):

        self.version.status = "approved"

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Supporting fact is no longer eligible."
            )
        )

        with self.assertRaises(
            StorybookReadinessError
        ):

            self.publish()

        self.assertEqual(
            self.version.status,
            "approved",
        )

        self.assertIsNone(
            self.version.published_at
        )

        self.mock_replacement.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_publication_replaces_previous_version(self):

        self.version.status = "approved"

        previous_version_id = uuid.uuid4()

        self.mock_replacement.return_value = (
            previous_version_id
        )

        result = self.publish()

        self.assertEqual(
            result["replaced_version_id"],
            str(previous_version_id),
        )

        self.mock_replacement.assert_called_once()

    def test_first_publication_has_no_replacement(self):

        self.version.status = "approved"

        result = self.publish()

        self.assertIsNone(
            result["replaced_version_id"]
        )

    # --------------------------------------------------
    # Withdrawal
    # --------------------------------------------------

    def test_withdraw_published_version(self):

        self.version.status = "published"

        self.storybook.status = "published"

        result = self.withdraw()

        self.assertEqual(
            result["status"],
            "withdrawn",
        )

        self.assertEqual(
            result["storybook_status"],
            "draft",
        )

        self.db.commit.assert_called_once()

    def test_withdrawal_records_audit_fields(self):

        self.version.status = "published"

        self.withdraw()

        self.assertEqual(
            self.version.withdrawn_by,
            self.administrator_id,
        )

        self.assertIsNotNone(
            self.version.withdrawn_at
        )

        self.assertEqual(
            self.version.withdrawal_reason,
            self.withdrawal_reason,
        )

    def test_withdrawal_does_not_require_readiness(self):

        self.version.status = "published"

        self.mock_readiness.side_effect = (
            StorybookReadinessError(
                "Source permission expired."
            )
        )

        result = self.withdraw()

        self.assertEqual(
            result["status"],
            "withdrawn",
        )

        self.mock_readiness.assert_not_called()

    def test_withdrawn_version_cannot_republish(self):

        self.version.status = "withdrawn"

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.publish()

        self.db.commit.assert_not_called()

    def test_withdrawal_preserves_publication_history(self):

        self.version.status = "published"

        publisher_id = uuid.uuid4()

        published_at = datetime.now(timezone.utc)

        self.version.published_by = publisher_id

        self.version.published_at = published_at

        self.withdraw()

        self.assertEqual(
            self.version.published_by,
            publisher_id,
        )

        self.assertEqual(
            self.version.published_at,
            published_at,
        )

    # --------------------------------------------------
    # Authorization and transaction tests
    # --------------------------------------------------

    def test_unauthorized_lifecycle_operation(self):

        self.mock_admin.side_effect = (
            StorybookAdministratorError(
                "Administrator access required."
            )
        )

        with self.assertRaises(
            StorybookAdministratorError
        ):

            self.submit()

        self.mock_lock.assert_not_called()

        self.mock_readiness.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_missing_storybook_version(self):

        self.mock_lock.side_effect = (
            StorybookVersionNotFoundError(
                "Storybook version not found."
            )
        )

        with self.assertRaises(
            StorybookVersionNotFoundError
        ):

            self.submit()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_invalid_review_notes_prevent_locking(self):

        self.version.status = "pending_review"

        self.review_notes = "Short"

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.approve()

        self.mock_lock.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_invalid_withdrawal_reason(self):

        self.version.status = "published"

        self.withdrawal_reason = ""

        with self.assertRaises(
            StorybookLifecycleError
        ):

            self.withdraw()

        self.mock_lock.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_commit_failure_rolls_back(self):

        self.db.commit.side_effect = RuntimeError(
            "Simulated database commit failure."
        )

        with self.assertRaises(RuntimeError):

            self.submit()

        self.db.rollback.assert_called_once()

    def test_replacement_failure_rolls_back(self):

        self.version.status = "approved"

        self.mock_replacement.side_effect = (
            RuntimeError(
                "Simulated replacement failure."
            )
        )

        with self.assertRaises(RuntimeError):

            self.publish()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_unknown_operation_blocked(self):

        with self.assertRaises(
            StorybookLifecycleError
        ):

            perform_storybook_transition(
                db=self.db,
                story_version_id=self.version_id,
                administrator_id=self.administrator_id,
                operation="invalid",
            )

        self.mock_admin.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_dependency_locking_for_submission(self):

        self.submit()

        self.mock_lock.assert_called_once_with(
            db=self.db,
            version_id=self.version_id,
            validate_dependencies=True,
        )

    def test_dependency_locking_for_rejection(self):

        self.version.status = "pending_review"

        self.reject()

        self.mock_lock.assert_called_once_with(
            db=self.db,
            version_id=self.version_id,
            validate_dependencies=False,
        )

    def test_dependency_locking_for_withdrawal(self):

        self.version.status = "published"

        self.withdraw()

        self.mock_lock.assert_called_once_with(
            db=self.db,
            version_id=self.version_id,
            validate_dependencies=False,
        )

    # --------------------------------------------------
    # Approval fingerprint integration
    # --------------------------------------------------

    def test_approval_stores_content_fingerprint(self):

        self.version.status = "pending_review"

        self.approve()

        self.mock_fingerprint.assert_called_once_with(
            db=self.db,
            story_version_id=self.version_id,
        )

        self.assertEqual(
            self.version.approved_content_fingerprint,
            "a" * 64,
        )

        self.mock_integrity.assert_not_called()

        self.db.commit.assert_called_once()

    def test_rejection_clears_content_fingerprint(self):

        self.version.status = "pending_review"

        self.version.approved_content_fingerprint = "a" * 64

        self.reject()

        self.assertIsNone(
            self.version.approved_content_fingerprint
        )

        self.mock_fingerprint.assert_not_called()

        self.mock_integrity.assert_not_called()

    def test_publication_verifies_content_fingerprint(self):

        self.version.status = "approved"

        self.version.approved_content_fingerprint = "a" * 64

        self.publish()

        self.mock_integrity.assert_called_once_with(
            db=self.db,
            story_version_id=self.version_id,
        )

        self.mock_fingerprint.assert_not_called()

        self.assertEqual(
            self.version.approved_content_fingerprint,
            "a" * 64,
        )

    def test_fingerprint_mismatch_blocks_replacement(self):

        self.version.status = "approved"

        self.version.approved_content_fingerprint = "a" * 64

        self.mock_integrity.side_effect = (
            StorybookIntegrityError(
                "Storybook content changed after approval."
            )
        )

        with self.assertRaises(StorybookIntegrityError):

            self.publish()

        self.assertEqual(
            self.version.status,
            "approved",
        )

        self.assertIsNone(self.version.published_at)

        self.mock_replacement.assert_not_called()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()

    def test_fingerprint_generation_failure_blocks_approval(self):

        self.version.status = "pending_review"

        self.mock_fingerprint.side_effect = (
            StorybookIntegrityError(
                "Storybook content cannot be fingerprinted."
            )
        )

        with self.assertRaises(StorybookIntegrityError):

            self.approve()

        self.assertEqual(
            self.version.status,
            "pending_review",
        )

        self.assertIsNone(self.version.reviewed_at)

        self.assertIsNone(
            self.version.approved_content_fingerprint
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_called_once()


    def test_complete_lifecycle(self):

        self.assertEqual(
            self.submit()["status"],
            "pending_review",
        )

        self.assertEqual(
            self.approve()["status"],
            "approved",
        )

        self.assertEqual(
            self.publish()["status"],
            "published",
        )

        self.assertEqual(
            self.withdraw()["status"],
            "withdrawn",
        )

        self.assertEqual(
            self.db.commit.call_count,
            4,
        )

        self.assertEqual(
            self.mock_readiness.call_count,
            3,
        )

        self.db.rollback.assert_not_called()


# ======================================================
# PUBLICATION REPLACEMENT HELPER TESTS
# ======================================================


class TestStorybookPublicationReplacement(
    unittest.TestCase
):

    def setUp(self):

        self.db = MagicMock()

        self.administrator_id = uuid.uuid4()

        self.storybook_id = uuid.uuid4()

        self.now = datetime.now(timezone.utc)

        self.version = SimpleNamespace(
            id=uuid.uuid4(),
            storybook_id=self.storybook_id,
            age_band="4-6",
            language_code="en",
            version_number=2,
            status="approved",
        )

        self.previous_version = SimpleNamespace(
            id=uuid.uuid4(),
            storybook_id=self.storybook_id,
            age_band="4-6",
            language_code="en",
            version_number=1,
            status="published",
            published_at=self.now,
            withdrawn_by=None,
            withdrawn_at=None,
            withdrawal_reason=None,
        )

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = (
                self.previous_version
            )

    def replace(self):

        return withdraw_previous_published_version(
            db=self.db,
            version=self.version,
            administrator_id=self.administrator_id,
            now=self.now,
        )

    def test_previous_version_is_withdrawn(self):

        result = self.replace()

        self.assertEqual(
            result,
            self.previous_version.id,
        )

        self.assertEqual(
            self.previous_version.status,
            "withdrawn",
        )

    def test_replacement_audit_fields(self):

        self.replace()

        self.assertEqual(
            self.previous_version.withdrawn_by,
            self.administrator_id,
        )

        self.assertEqual(
            self.previous_version.withdrawn_at,
            self.now,
        )

        self.assertIn(
            "Replaced by storybook version 2",
            self.previous_version.withdrawal_reason,
        )

    def test_replacement_flushes_before_publication(self):

        self.replace()

        self.db.flush.assert_called_once()

        self.db.commit.assert_not_called()

    def test_no_previous_published_version(self):

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = None

        result = self.replace()

        self.assertIsNone(result)

        self.db.flush.assert_not_called()

    def test_replacement_does_not_publish_new_version(self):

        self.replace()

        self.assertEqual(
            self.version.status,
            "approved",
        )


# ======================================================
# PARENT STORYBOOK STATUS TESTS
# ======================================================


class TestParentStorybookStatus(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.storybook = SimpleNamespace(
            id=uuid.uuid4(),
            status="draft",
        )

    def test_published_version_exists(self):

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = (
                uuid.uuid4()
            )

        refresh_storybook_status(
            self.db,
            self.storybook,
        )

        self.assertEqual(
            self.storybook.status,
            "published",
        )

    def test_no_published_versions(self):

        self.storybook.status = "published"

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = None

        refresh_storybook_status(
            self.db,
            self.storybook,
        )

        self.assertEqual(
            self.storybook.status,
            "draft",
        )

    def test_parent_status_helper_does_not_commit(self):

        self.db.execute.return_value \
            .scalar_one_or_none.return_value = None

        refresh_storybook_status(
            self.db,
            self.storybook,
        )

        self.db.flush.assert_called_once()

        self.db.commit.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)