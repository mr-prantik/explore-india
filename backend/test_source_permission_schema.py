
import unittest

from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from app.schemas.knowledge import (
    KnowledgeSourceReviewRequest,
)


class TestSourcePermissionSchema(unittest.TestCase):

    def setUp(self):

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
            "review_notes": "Simulated licensing review.",
        }

        self.permission_fields = [
            "automated_retrieval_allowed",
            "ai_processing_allowed",
            "evidence_storage_allowed",
            "educational_adaptation_allowed",
            "commercial_use_allowed",
        ]

    def validate(self, **changes):

        payload = {
            **self.payload,
            **changes,
        }

        return KnowledgeSourceReviewRequest(
            **payload
        )

    def test_valid_approval(self):

        result = self.validate()

        self.assertEqual(
            result.decision,
            "approved",
        )

        self.assertTrue(
            result.ai_processing_allowed
        )

    def test_valid_rejection(self):

        result = KnowledgeSourceReviewRequest(
            decision="rejected"
        )

        self.assertEqual(
            result.decision,
            "rejected",
        )

    def test_invalid_decision(self):

        with self.assertRaises(ValidationError):

            self.validate(decision="pending")

    def test_missing_license_name(self):

        with self.assertRaises(ValidationError):

            self.validate(license_name=None)

    def test_missing_license_info(self):

        with self.assertRaises(ValidationError):

            self.validate(license_info=None)

    def test_missing_policy_url(self):

        with self.assertRaises(ValidationError):

            self.validate(policy_url=None)

    def test_missing_review_notes(self):

        with self.assertRaises(ValidationError):

            self.validate(review_notes=None)

    def test_whitespace_documentation(self):

        for field in [
            "license_name",
            "license_info",
            "policy_url",
            "review_notes",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: "   "})

    def test_unknown_required_permissions(self):

        for field in self.permission_fields:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: None})

    def test_denied_required_permissions(self):

        for field in self.permission_fields:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: False})

    def test_missing_required_permissions(self):

        for field in self.permission_fields:

            with self.subTest(field=field):

                payload = self.payload.copy()

                payload.pop(field)

                with self.assertRaises(ValidationError):

                    KnowledgeSourceReviewRequest(
                        **payload
                    )

    def test_string_permissions_blocked(self):

        for field in self.permission_fields:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: "true"})

    def test_integer_permissions_blocked(self):

        for field in self.permission_fields:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: 1})

    def test_unknown_attribution_requirement(self):

        with self.assertRaises(ValidationError):

            self.validate(attribution_required=None)

    def test_missing_required_attribution(self):

        with self.assertRaises(ValidationError):

            self.validate(attribution_text=None)

    def test_whitespace_attribution(self):

        with self.assertRaises(ValidationError):

            self.validate(attribution_text="   ")

    def test_attribution_not_required(self):

        result = self.validate(
            attribution_required=False,
            attribution_text=None,
        )

        self.assertFalse(
            result.attribution_required
        )

    def test_no_permission_expiry(self):

        result = self.validate(
            permission_expires_at=None
        )

        self.assertIsNone(
            result.permission_expires_at
        )

    def test_future_permission_expiry(self):

        expiry = (
            datetime.now(timezone.utc)
            + timedelta(days=30)
        )

        result = self.validate(
            permission_expires_at=expiry
        )

        self.assertEqual(
            result.permission_expires_at,
            expiry,
        )

    def test_expired_permission(self):

        expiry = (
            datetime.now(timezone.utc)
            - timedelta(days=1)
        )

        with self.assertRaises(ValidationError):

            self.validate(
                permission_expires_at=expiry
            )

    def test_timezone_missing(self):

        expiry = (
            datetime.now(timezone.utc)
            + timedelta(days=30)
        ).replace(tzinfo=None)

        with self.assertRaises(ValidationError):

            self.validate(
                permission_expires_at=expiry
            )

    def test_backend_audit_fields_blocked(self):

        for field in [
            "reviewed_by",
            "reviewed_at",
            "permission_reviewed_at",
            "robots_allowed",
            "robots_checked_at",
            "verification_status",
        ]:

            with self.subTest(field=field):

                with self.assertRaises(ValidationError):

                    self.validate(**{field: None})

    def test_text_normalization(self):

        result = self.validate(
            license_name="  Simulated License  ",
            review_notes="  Reviewed test policy.  ",
        )

        self.assertEqual(
            result.license_name,
            "Simulated License",
        )

        self.assertEqual(
            result.review_notes,
            "Reviewed test policy.",
        )

    def test_license_name_length(self):

        with self.assertRaises(ValidationError):

            self.validate(
                license_name="A" * 201
            )

    def test_rejection_with_denied_permissions(self):

        result = KnowledgeSourceReviewRequest(
            decision="rejected",
            automated_retrieval_allowed=False,
            ai_processing_allowed=False,
            commercial_use_allowed=False,
        )

        self.assertEqual(
            result.decision,
            "rejected",
        )

    def test_rejection_with_expired_permission(self):

        result = KnowledgeSourceReviewRequest(
            decision="rejected",
            permission_expires_at=(
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ),
        )

        self.assertEqual(
            result.decision,
            "rejected",
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
