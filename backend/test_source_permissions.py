
import unittest

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.source_permissions import (
    ALL_USAGE_PERMISSIONS,
    OPERATION_PERMISSIONS,
    SourceOperation,
    SourcePermissionError,
    validate_policy_url,
    validate_approval_permissions,
    validate_source_permissions,
    is_source_permitted,
)


class TestSourcePermissions(unittest.TestCase):

    def setUp(self):

        self.now = datetime(
            2026, 12, 29, 10, 0,
            tzinfo=timezone.utc,
        )

        self.source = SimpleNamespace(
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
            attribution_text="Simulated Test Publisher",

            permission_reviewed_at=(
                self.now - timedelta(days=1)
            ),

            permission_expires_at=(
                self.now + timedelta(days=30)
            ),

            robots_allowed=True,

            robots_checked_at=(
                self.now - timedelta(days=1)
            ),

            reviewed_at=(
                self.now - timedelta(days=1)
            ),

            review_notes="Simulated licensing review.",
        )

    def make_source(self, **changes):

        return SimpleNamespace(
            **{
                **vars(self.source),
                **changes,
            }
        )

    def validate(
        self,
        operation=SourceOperation.STORYBOOK_GENERATION,
        **changes,
    ):

        validate_source_permissions(
            self.make_source(**changes),
            operation,
            now=self.now,
        )

    # -------------------------------------------------
    # Successful operations
    # -------------------------------------------------

    def test_valid_approval(self):

        validate_approval_permissions(
            self.source,
            now=self.now,
        )

    def test_all_runtime_operations_allowed(self):

        for operation in SourceOperation:

            with self.subTest(operation=operation):

                self.validate(operation)

    def test_approval_before_robots_check(self):

        source = self.make_source(
            verification_status="pending",
            robots_allowed=None,
            robots_checked_at=None,
            permission_reviewed_at=None,
            reviewed_at=None,
        )

        validate_approval_permissions(
            source,
            now=self.now,
        )

    def test_valid_boolean_permission_check(self):

        self.assertTrue(
            is_source_permitted(
                self.source,
                SourceOperation.RETRIEVAL,
                now=self.now,
            )
        )

    # -------------------------------------------------
    # Source verification
    # -------------------------------------------------

    def test_missing_source(self):

        with self.assertRaises(SourcePermissionError):

            validate_source_permissions(
                None,
                SourceOperation.RETRIEVAL,
                now=self.now,
            )

    def test_pending_source_blocked(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                verification_status="pending"
            )

    def test_rejected_source_blocked(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                verification_status="rejected"
            )

    def test_unknown_source_status_blocked(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                verification_status="unknown"
            )

    def test_revoked_source_boolean_check(self):

        source = self.make_source(
            verification_status="rejected"
        )

        self.assertFalse(
            is_source_permitted(
                source,
                SourceOperation.STORYBOOK_GENERATION,
                now=self.now,
            )
        )

    # -------------------------------------------------
    # Required permissions
    # -------------------------------------------------

    def test_denied_approval_permissions(self):

        for field in ALL_USAGE_PERMISSIONS:

            with self.subTest(field=field):

                source = self.make_source(
                    **{field: False}
                )

                with self.assertRaises(
                    SourcePermissionError
                ):

                    validate_approval_permissions(
                        source,
                        now=self.now,
                    )

    def test_unknown_approval_permissions(self):

        for field in ALL_USAGE_PERMISSIONS:

            with self.subTest(field=field):

                source = self.make_source(
                    **{field: None}
                )

                with self.assertRaises(
                    SourcePermissionError
                ):

                    validate_approval_permissions(
                        source,
                        now=self.now,
                    )

    def test_denied_runtime_permissions(self):

        for operation, fields in (
            OPERATION_PERMISSIONS.items()
        ):

            for field in fields:

                with self.subTest(
                    operation=operation,
                    field=field,
                ):

                    with self.assertRaises(
                        SourcePermissionError
                    ):

                        self.validate(
                            operation,
                            **{field: False},
                        )

    def test_unknown_runtime_permissions(self):

        for operation, fields in (
            OPERATION_PERMISSIONS.items()
        ):

            for field in fields:

                with self.subTest(
                    operation=operation,
                    field=field,
                ):

                    with self.assertRaises(
                        SourcePermissionError
                    ):

                        self.validate(
                            operation,
                            **{field: None},
                        )

    def test_invalid_permission_types(self):

        for value in ["true", 1, "yes", []]:

            with self.subTest(value=value):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(
                        automated_retrieval_allowed=value
                    )

    def test_missing_permission_attribute(self):

        source = self.make_source()

        del source.ai_processing_allowed

        with self.assertRaises(SourcePermissionError):

            validate_source_permissions(
                source,
                SourceOperation.AI_PROCESSING,
                now=self.now,
            )

    def test_retrieval_stage_isolation(self):

        self.validate(
            SourceOperation.RETRIEVAL,
            ai_processing_allowed=False,
            evidence_storage_allowed=False,
            educational_adaptation_allowed=False,
            commercial_use_allowed=False,
        )

    def test_ai_processing_stage_isolation(self):

        self.validate(
            SourceOperation.AI_PROCESSING,
            evidence_storage_allowed=False,
            educational_adaptation_allowed=False,
            commercial_use_allowed=False,
        )

    def test_fact_storage_stage_isolation(self):

        self.validate(
            SourceOperation.FACT_STORAGE,
            educational_adaptation_allowed=False,
            commercial_use_allowed=False,
        )

    def test_unsupported_operation(self):

        with self.assertRaises(SourcePermissionError):

            self.validate("unsupported_operation")

    # -------------------------------------------------
    # Licensing documentation
    # -------------------------------------------------

    def test_missing_license_name(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(license_name=None)

    def test_missing_license_information(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(license_info=None)

    def test_whitespace_license_documentation(self):

        for field in [
            "license_name",
            "license_info",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(**{field: "   "})

    def test_oversized_license_name(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                license_name="A" * 201
            )

    def test_oversized_license_information(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                license_info="A" * 5001
            )

    def test_missing_review_notes(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(review_notes=None)

    def test_approval_requires_review_notes(self):

        source = self.make_source(
            review_notes=None
        )

        with self.assertRaises(SourcePermissionError):

            validate_approval_permissions(
                source,
                now=self.now,
            )

    def test_stored_extended_review_notes(self):

        self.validate(
            review_notes="A" * 5100
        )

    # -------------------------------------------------
    # Policy URL validation
    # -------------------------------------------------

    def test_valid_policy_urls(self):

        urls = [
            "https://example.com/policy",
            "https://example.com:443/policy",
            "https://example.com/",
            "https://example.com/policy?version=2",
        ]

        for url in urls:

            with self.subTest(url=url):

                self.assertTrue(
                    validate_policy_url(url)
                )

    def test_invalid_policy_urls(self):

        urls = [
            None,
            "",
            "   ",
            "http://example.com/policy",
            "ftp://example.com/policy",
            "https://",
            "https://user:password@example.com/",
            "https://user@example.com/",
            "https://example.com:8080/",
            "https://example.com:invalid/",
            "https://example.com/a b",
            "https://[invalid",
            123,
        ]

        for url in urls:

            with self.subTest(url=url):

                self.assertFalse(
                    validate_policy_url(url)
                )

    def test_oversized_policy_url(self):

        url = (
            "https://example.com/"
            + "a" * 1000
        )

        self.assertFalse(
            validate_policy_url(url)
        )

    def test_invalid_policy_blocks_operation(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                policy_url="http://example.com/"
            )

    # -------------------------------------------------
    # Attribution requirements
    # -------------------------------------------------

    def test_unknown_attribution_requirement(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                attribution_required=None
            )

    def test_invalid_attribution_type(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                attribution_required=1
            )

    def test_missing_attribution_text(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                attribution_required=True,
                attribution_text=None,
            )

    def test_whitespace_attribution_text(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                attribution_text="   "
            )

    def test_attribution_not_required(self):

        self.validate(
            attribution_required=False,
            attribution_text=None,
        )

    def test_optional_attribution_text(self):

        self.validate(
            attribution_required=False,
            attribution_text="Optional publisher credit.",
        )

    def test_oversized_attribution_text(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                attribution_text="A" * 5001
            )

    # -------------------------------------------------
    # Permission expiration
    # -------------------------------------------------

    def test_no_fixed_expiration(self):

        self.validate(
            permission_expires_at=None
        )

    def test_future_expiration(self):

        self.validate(
            permission_expires_at=(
                self.now + timedelta(days=1)
            )
        )

    def test_expired_permissions(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                permission_expires_at=(
                    self.now - timedelta(seconds=1)
                )
            )

    def test_exact_expiration_boundary(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                permission_expires_at=self.now
            )

    def test_naive_expiration_datetime(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                permission_expires_at=(
                    self.now + timedelta(days=1)
                ).replace(tzinfo=None)
            )

    def test_invalid_expiration_type(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                permission_expires_at="2027-12-31"
            )

    def test_expiration_blocks_approval(self):

        source = self.make_source(
            permission_expires_at=(
                self.now - timedelta(days=1)
            )
        )

        with self.assertRaises(SourcePermissionError):

            validate_approval_permissions(
                source,
                now=self.now,
            )

    # -------------------------------------------------
    # Robots and audit validation
    # -------------------------------------------------

    def test_robots_denied(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                robots_allowed=False
            )

    def test_robots_unknown(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                robots_allowed=None
            )

    def test_invalid_robots_type(self):

        with self.assertRaises(SourcePermissionError):

            self.validate(
                robots_allowed=1
            )

    def test_missing_audit_timestamps(self):

        for field in [
            "permission_reviewed_at",
            "reviewed_at",
            "robots_checked_at",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(**{field: None})

    def test_future_audit_timestamps(self):

        future = (
            self.now + timedelta(days=1)
        )

        for field in [
            "permission_reviewed_at",
            "reviewed_at",
            "robots_checked_at",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(**{field: future})

    def test_naive_audit_timestamps(self):

        naive = (
            self.now - timedelta(days=1)
        ).replace(tzinfo=None)

        for field in [
            "permission_reviewed_at",
            "reviewed_at",
            "robots_checked_at",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(**{field: naive})

    def test_invalid_audit_timestamp_types(self):

        for field in [
            "permission_reviewed_at",
            "reviewed_at",
            "robots_checked_at",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(
                    SourcePermissionError
                ):

                    self.validate(
                        **{field: "invalid timestamp"}
                    )

    def test_naive_current_time(self):

        with self.assertRaises(SourcePermissionError):

            validate_source_permissions(
                self.source,
                SourceOperation.RETRIEVAL,
                now=self.now.replace(tzinfo=None),
            )

    def test_expired_source_boolean_check(self):

        source = self.make_source(
            permission_expires_at=self.now
        )

        self.assertFalse(
            is_source_permitted(
                source,
                SourceOperation.RETRIEVAL,
                now=self.now,
            )
        )

    def test_missing_source_boolean_check(self):

        self.assertFalse(
            is_source_permitted(
                None,
                SourceOperation.RETRIEVAL,
                now=self.now,
            )
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
