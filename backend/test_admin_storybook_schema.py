import unittest
import uuid

from datetime import datetime, timezone
from types import SimpleNamespace

from pydantic import ValidationError

from app.schemas.admin_storybook import (
    StorybookGenerationRequest,
    StorybookReviewRequest,
    StorybookWithdrawalRequest,
    StorybookSummaryResponse,
    StorybookListResponse,
    StorybookVersionSummaryResponse,
    StorybookVersionListResponse,
    StorybookVersionDetailResponse,
    StorybookGenerationResponse,
    StorybookReadinessResponse,
    StorybookIntegrityResponse,
    StorybookLifecycleResponse,
)


# ======================================================
# GENERATION REQUEST TESTS
# ======================================================


class TestStorybookGenerationRequest(unittest.TestCase):

    def setUp(self):

        self.payload = {
            "destination_id": uuid.uuid4(),
            "category_id": uuid.uuid4(),
            "age_band": "4-6",
            "language_code": "en",
        }

    def test_valid_generation_request(self):

        request = StorybookGenerationRequest(
            **self.payload
        )

        self.assertEqual(
            request.destination_id,
            self.payload["destination_id"],
        )

        self.assertEqual(
            request.category_id,
            self.payload["category_id"],
        )

        self.assertEqual(
            request.age_band,
            "4-6",
        )

    def test_default_language(self):

        self.payload.pop("language_code")

        request = StorybookGenerationRequest(
            **self.payload
        )

        self.assertEqual(
            request.language_code,
            "en",
        )

    def test_all_supported_age_bands(self):

        for age_band in (
            "4-6",
            "7-8",
            "9-10",
        ):

            with self.subTest(
                age_band=age_band
            ):

                request = StorybookGenerationRequest(
                    **{
                        **self.payload,
                        "age_band": age_band,
                    }
                )

                self.assertEqual(
                    request.age_band,
                    age_band,
                )

    def test_invalid_age_bands(self):

        for age_band in (
            "0-3",
            "11-14",
            "adult",
            "",
            None,
            6,
        ):

            with self.subTest(
                age_band=age_band
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookGenerationRequest(
                        **{
                            **self.payload,
                            "age_band": age_band,
                        }
                    )

    def test_unsupported_languages(self):

        for language in (
            "hi",
            "bn",
            "ta",
            "en-US",
            "",
            None,
        ):

            with self.subTest(
                language=language
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookGenerationRequest(
                        **{
                            **self.payload,
                            "language_code": language,
                        }
                    )

    def test_invalid_destination_uuid(self):

        self.payload["destination_id"] = (
            "invalid-uuid"
        )

        with self.assertRaises(
            ValidationError
        ):

            StorybookGenerationRequest(
                **self.payload
            )

    def test_invalid_category_uuid(self):

        self.payload["category_id"] = (
            "invalid-uuid"
        )

        with self.assertRaises(
            ValidationError
        ):

            StorybookGenerationRequest(
                **self.payload
            )

    def test_missing_required_fields(self):

        for field in (
            "destination_id",
            "category_id",
            "age_band",
        ):

            with self.subTest(field=field):

                payload = self.payload.copy()

                payload.pop(field)

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookGenerationRequest(
                        **payload
                    )

    def test_backend_controlled_fields_blocked(self):

        forbidden_fields = {
            "status": "published",

            "reviewed_by": str(uuid.uuid4()),

            "published_by": str(uuid.uuid4()),

            "approved_content_fingerprint": (
                "a" * 64
            ),

            "knowledge_fact_ids": [
                str(uuid.uuid4())
            ],

            "source_permissions": {
                "commercial_use_allowed": True
            },
        }

        for field, value in (
            forbidden_fields.items()
        ):

            with self.subTest(field=field):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookGenerationRequest(
                        **{
                            **self.payload,
                            field: value,
                        }
                    )


# ======================================================
# REVIEW REQUEST TESTS
# ======================================================


class TestStorybookReviewRequest(unittest.TestCase):

    def test_valid_approval_request(self):

        request = StorybookReviewRequest(
            decision="approved",
            review_notes=(
                "Verified factual accuracy "
                "and educational content."
            ),
        )

        self.assertEqual(
            request.decision,
            "approved",
        )

    def test_valid_rejection_request(self):

        request = StorybookReviewRequest(
            decision="rejected",
            review_notes=(
                "Storybook requires correction."
            ),
        )

        self.assertEqual(
            request.decision,
            "rejected",
        )

    def test_invalid_review_decisions(self):

        for decision in (
            "draft",
            "published",
            "withdrawn",
            "approve",
            "",
            None,
        ):

            with self.subTest(
                decision=decision
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookReviewRequest(
                        decision=decision,
                        review_notes=(
                            "Verified educational content."
                        ),
                    )

    def test_missing_review_notes(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookReviewRequest(
                decision="approved",
            )

    def test_invalid_review_notes(self):

        invalid_notes = [
            "",
            " ",
            "Short",
            "x" * 5001,
            None,
            123,
        ]

        for notes in invalid_notes:

            with self.subTest(
                notes_type=type(notes)
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookReviewRequest(
                        decision="approved",
                        review_notes=notes,
                    )

    def test_review_notes_are_trimmed(self):

        request = StorybookReviewRequest(
            decision="approved",
            review_notes=(
                "   Verified child-safe content.   "
            ),
        )

        self.assertEqual(
            request.review_notes,
            "Verified child-safe content.",
        )

    def test_review_notes_length_boundaries(self):

        for length in (10, 5000):

            with self.subTest(length=length):

                request = StorybookReviewRequest(
                    decision="approved",
                    review_notes="x" * length,
                )

                self.assertEqual(
                    len(request.review_notes),
                    length,
                )

    def test_reviewer_identity_spoofing_blocked(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookReviewRequest(
                decision="approved",
                review_notes=(
                    "Verified educational content."
                ),
                reviewed_by=uuid.uuid4(),
            )

    def test_backend_review_audit_fields_blocked(self):

        fields = {
            "reviewed_at": (
                datetime.now(timezone.utc)
                .isoformat()
            ),

            "status": "approved",

            "approved_content_fingerprint": (
                "a" * 64
            ),

            "published_at": (
                datetime.now(timezone.utc)
                .isoformat()
            ),
        }

        for field, value in fields.items():

            with self.subTest(field=field):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookReviewRequest(
                        **{
                            "decision": "approved",
                            "review_notes": (
                                "Verified educational content."
                            ),
                            field: value,
                        }
                    )


# ======================================================
# WITHDRAWAL REQUEST TESTS
# ======================================================


class TestStorybookWithdrawalRequest(unittest.TestCase):

    def test_valid_withdrawal_request(self):

        request = StorybookWithdrawalRequest(
            withdrawal_reason=(
                "Source permission has expired."
            ),
        )

        self.assertEqual(
            request.withdrawal_reason,
            "Source permission has expired.",
        )

    def test_missing_withdrawal_reason(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookWithdrawalRequest()

    def test_invalid_withdrawal_reasons(self):

        for reason in (
            "",
            "   ",
            "Short",
            "x" * 5001,
            None,
            123,
        ):

            with self.subTest(
                reason_type=type(reason)
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookWithdrawalRequest(
                        withdrawal_reason=reason,
                    )

    def test_withdrawal_reason_is_trimmed(self):

        request = StorybookWithdrawalRequest(
            withdrawal_reason=(
                "   Source permission revoked.   "
            ),
        )

        self.assertEqual(
            request.withdrawal_reason,
            "Source permission revoked.",
        )

    def test_withdrawal_reason_length_boundaries(self):

        for length in (10, 5000):

            with self.subTest(length=length):

                request = StorybookWithdrawalRequest(
                    withdrawal_reason="x" * length,
                )

                self.assertEqual(
                    len(request.withdrawal_reason),
                    length,
                )

    def test_withdrawal_identity_spoofing_blocked(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookWithdrawalRequest(
                withdrawal_reason=(
                    "Withdrawn for content review."
                ),
                withdrawn_by=uuid.uuid4(),
            )

    def test_withdrawal_audit_fields_blocked(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookWithdrawalRequest(
                withdrawal_reason=(
                    "Withdrawn for content review."
                ),
                withdrawn_at=datetime.now(
                    timezone.utc
                ),
            )


# ======================================================
# RESPONSE FIXTURES
# ======================================================


class StorybookResponseFixture:

    def setUp(self):

        self.now = datetime.now(
            timezone.utc
        )

        self.storybook_id = uuid.uuid4()

        self.version_id = uuid.uuid4()

        self.destination_id = uuid.uuid4()

        self.category_id = uuid.uuid4()

        self.source_id = uuid.uuid4()

        self.fact_id = uuid.uuid4()

        self.page_id = uuid.uuid4()

        self.activity_id = uuid.uuid4()

        self.administrator_id = uuid.uuid4()

        self.storybook = {
            "id": self.storybook_id,

            "destination_id": (
                self.destination_id
            ),

            "category_id": self.category_id,

            "title": "Explore Rajasthan",

            "description": (
                "An educational adventure."
            ),

            "cover_image": None,

            "status": "draft",

            "created_at": self.now,
        }

        self.version = {
            "id": self.version_id,

            "storybook_id": self.storybook_id,

            "age_band": "4-6",

            "language_code": "en",

            "version_number": 1,

            "title": "A Magical Train Journey",

            "description": (
                "Discover Rajasthan with "
                "our magical train."
            ),

            "status": "draft",

            "created_at": self.now,

            "generated_at": self.now,

            "submitted_at": None,

            "reviewed_by": None,

            "reviewed_at": None,

            "review_notes": None,

            "approved_content_fingerprint": None,

            "published_by": None,

            "published_at": None,

            "withdrawn_by": None,

            "withdrawn_at": None,

            "withdrawal_reason": None,
        }

        self.fact = {
            "id": self.fact_id,

            "destination_id": (
                self.destination_id
            ),

            "category_id": self.category_id,

            "knowledge_source_id": (
                self.source_id
            ),

            "fact_text": (
                "Jaipur is the capital "
                "of Rajasthan."
            ),

            "evidence_excerpt": (
                "Jaipur is the capital "
                "of Rajasthan."
            ),

            "source_locator": (
                "https://example.com/test-source"
            ),

            "review_status": "approved",

            "reviewed_by": (
                self.administrator_id
            ),

            "reviewed_at": self.now,

            "review_notes": (
                "Verified simulated knowledge fact."
            ),

            "created_at": self.now,
        }

        self.page_fact_reference = {
            "id": uuid.uuid4(),

            "knowledge_fact_id": self.fact_id,

            "story_page_id": self.page_id,

            "story_activity_id": None,

            "fact_fingerprint": "a" * 64,

            "created_at": self.now,

            "fact": self.fact,
        }

        self.activity_fact_reference = {
            **self.page_fact_reference,

            "id": uuid.uuid4(),

            "story_page_id": None,

            "story_activity_id": (
                self.activity_id
            ),
        }

        self.version_source_reference = {
            "id": uuid.uuid4(),

            "knowledge_source_id": (
                self.source_id
            ),

            "story_version_id": (
                self.version_id
            ),

            "story_page_id": None,

            "publisher_snapshot": (
                "Simulated Publisher"
            ),

            "source_title_snapshot": (
                "Simulated Educational Source"
            ),

            "source_url_snapshot": (
                "https://example.com/test-source"
            ),

            "license_name_snapshot": (
                "Simulated License"
            ),

            "attribution_required_snapshot": True,

            "attribution_text_snapshot": (
                "Simulated attribution."
            ),

            "permission_reviewed_at_snapshot": (
                self.now
            ),

            "permission_expires_at_snapshot": (
                None
            ),
        }

        self.page_source_reference = {
            **self.version_source_reference,

            "id": uuid.uuid4(),

            "story_version_id": None,

            "story_page_id": self.page_id,
        }

        self.page = {
            "id": self.page_id,

            "story_version_id": (
                self.version_id
            ),

            "page_number": 1,

            "page_text": (
                "Our magical train arrives "
                "in Jaipur."
            ),

            "illustration_prompt": (
                "A friendly magical train."
            ),

            "illustration_url": None,

            "alt_text": "A colorful train.",

            "narration_url": None,

            "narration_status": "not_available",

            "fact_references": [
                self.page_fact_reference
            ],

            "source_references": [
                self.page_source_reference
            ],
        }

        self.activity = {
            "id": self.activity_id,

            "story_version_id": (
                self.version_id
            ),

            "page_id": self.page_id,

            "activity_type": "multiple_choice",

            "sequence": 1,

            "content": {
                "question": (
                    "What is the capital "
                    "of Rajasthan?"
                ),

                "options": [
                    "Jaipur",
                    "Delhi",
                    "Mumbai",
                ],

                "correct_option_index": 0,

                "explanation": (
                    "Jaipur is the capital."
                ),
            },

            "fact_references": [
                self.activity_fact_reference
            ],
        }

    def detail_payload(self):

        return {
            **self.version,

            "storybook": self.storybook,

            "pages": [self.page],

            "activities": [self.activity],

            "source_references": [
                self.version_source_reference
            ],
        }


# ======================================================
# STORYBOOK RESPONSE TESTS
# ======================================================


class TestStorybookResponses(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def test_storybook_summary(self):

        response = StorybookSummaryResponse(
            **self.storybook
        )

        self.assertEqual(
            response.id,
            self.storybook_id,
        )

        self.assertEqual(
            response.status,
            "draft",
        )

    def test_response_from_object_attributes(self):

        model = SimpleNamespace(
            **self.storybook
        )

        response = (
            StorybookSummaryResponse.model_validate(
                model
            )
        )

        self.assertEqual(
            response.id,
            self.storybook_id,
        )

    def test_invalid_storybook_status(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookSummaryResponse(
                **{
                    **self.storybook,
                    "status": "approved",
                }
            )

    def test_storybook_list_response(self):

        response = StorybookListResponse(
            items=[self.storybook],
            total=1,
            limit=50,
            offset=0,
            has_more=False,
        )

        self.assertEqual(
            len(response.items),
            1,
        )

        self.assertEqual(
            response.total,
            1,
        )

    def test_empty_storybook_list(self):

        response = StorybookListResponse(
            items=[],
            total=0,
            limit=50,
            offset=0,
            has_more=False,
        )

        self.assertEqual(
            response.items,
            [],
        )

    def test_invalid_pagination_values(self):

        baseline = {
            "items": [],
            "total": 0,
            "limit": 50,
            "offset": 0,
            "has_more": False,
        }

        invalid_values = [
            ("total", -1),
            ("limit", 0),
            ("limit", 101),
            ("offset", -1),
        ]

        for field, value in invalid_values:

            with self.subTest(
                field=field,
                value=value,
            ):

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookListResponse(
                        **{
                            **baseline,
                            field: value,
                        }
                    )


# ======================================================
# VERSION RESPONSE TESTS
# ======================================================


class TestStorybookVersionResponses(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def test_valid_draft_version_summary(self):

        response = (
            StorybookVersionSummaryResponse(
                **self.version
            )
        )

        self.assertEqual(
            response.status,
            "draft",
        )

        self.assertIsNone(
            response.approved_content_fingerprint
        )

    def test_all_version_statuses_supported(self):

        for status in (
            "draft",
            "pending_review",
            "approved",
            "rejected",
            "published",
            "withdrawn",
        ):

            with self.subTest(status=status):

                response = (
                    StorybookVersionSummaryResponse(
                        **{
                            **self.version,
                            "status": status,
                        }
                    )
                )

                self.assertEqual(
                    response.status,
                    status,
                )

    def test_invalid_version_status(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookVersionSummaryResponse(
                **{
                    **self.version,
                    "status": "unknown",
                }
            )

    def test_invalid_version_number(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookVersionSummaryResponse(
                **{
                    **self.version,
                    "version_number": 0,
                }
            )

    def test_version_list_response(self):

        response = StorybookVersionListResponse(
            items=[self.version],
            total=1,
            limit=50,
            offset=0,
            has_more=False,
        )

        self.assertEqual(
            response.items[0].id,
            self.version_id,
        )

    def test_invalid_version_list_pagination(self):

        with self.assertRaises(
            ValidationError
        ):

            StorybookVersionListResponse(
                items=[],
                total=0,
                limit=101,
                offset=0,
                has_more=False,
            )

    def test_complete_version_detail(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        self.assertEqual(
            response.id,
            self.version_id,
        )

        self.assertEqual(
            len(response.pages),
            1,
        )

        self.assertEqual(
            len(response.activities),
            1,
        )

        self.assertEqual(
            len(response.source_references),
            1,
        )

    def test_page_contains_fact_evidence(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        fact = (
            response.pages[0]
            .fact_references[0]
            .fact
        )

        self.assertEqual(
            fact.id,
            self.fact_id,
        )

        self.assertEqual(
            fact.evidence_excerpt,
            self.fact["evidence_excerpt"],
        )

    def test_activity_contains_answer_and_fact(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        activity = response.activities[0]

        self.assertEqual(
            activity.content[
                "correct_option_index"
            ],
            0,
        )

        self.assertEqual(
            activity.fact_references[0]
            .knowledge_fact_id,
            self.fact_id,
        )

    def test_source_attribution_preserved(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        source = response.source_references[0]

        self.assertTrue(
            source.attribution_required_snapshot
        )

        self.assertEqual(
            source.attribution_text_snapshot,
            "Simulated attribution.",
        )

    def test_nullable_media_metadata(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        page = response.pages[0]

        self.assertIsNone(
            page.illustration_url
        )

        self.assertIsNone(
            page.narration_url
        )

    def test_incomplete_activity_available_for_admin_review(
        self,
    ):

        self.activity["content"] = {
            "question": "Incomplete activity."
        }

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        self.assertEqual(
            response.activities[0].content,
            {
                "question": "Incomplete activity."
            },
        )

    def test_missing_fact_evidence_is_invalid_response(
        self,
    ):

        self.fact.pop("evidence_excerpt")

        with self.assertRaises(
            ValidationError
        ):

            StorybookVersionDetailResponse(
                **self.detail_payload()
            )

    def test_detail_json_serialization(self):

        response = (
            StorybookVersionDetailResponse(
                **self.detail_payload()
            )
        )

        serialized = response.model_dump(
            mode="json"
        )

        self.assertEqual(
            serialized["id"],
            str(self.version_id),
        )

        self.assertIsInstance(
            serialized["created_at"],
            str,
        )


# ======================================================
# GENERATION RESPONSE TESTS
# ======================================================


class TestStorybookGenerationResponse(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def generation_payload(self):

        return {
            "storybook_id": self.storybook_id,

            "story_version_id": self.version_id,

            "destination_id": self.destination_id,

            "destination": "Rajasthan",

            "category_id": self.category_id,

            "category": "Geography",

            "title": "A Magical Train Journey",

            "age_band": "4-6",

            "language_code": "en",

            "version_number": 1,

            "status": "draft",

            "page_count": 4,

            "activity_count": 2,

            "fact_reference_count": 6,

            "source_reference_count": 5,

            "distinct_source_count": 1,

            "requires_human_review": True,
        }

    def test_valid_generation_response(self):

        response = StorybookGenerationResponse(
            **self.generation_payload()
        )

        self.assertEqual(
            response.status,
            "draft",
        )

        self.assertTrue(
            response.requires_human_review
        )

    def test_generation_cannot_return_published_status(
        self,
    ):

        payload = self.generation_payload()

        payload["status"] = "published"

        with self.assertRaises(
            ValidationError
        ):

            StorybookGenerationResponse(
                **payload
            )

    def test_generation_requires_human_review(self):

        payload = self.generation_payload()

        payload["requires_human_review"] = (
            False
        )

        with self.assertRaises(
            ValidationError
        ):

            StorybookGenerationResponse(
                **payload
            )

    def test_negative_generation_counts_blocked(self):

        for field in (
            "page_count",
            "activity_count",
            "fact_reference_count",
            "source_reference_count",
            "distinct_source_count",
        ):

            with self.subTest(field=field):

                payload = (
                    self.generation_payload()
                )

                payload[field] = -1

                with self.assertRaises(
                    ValidationError
                ):

                    StorybookGenerationResponse(
                        **payload
                    )


# ======================================================
# READINESS RESPONSE TESTS
# ======================================================


class TestStorybookReadinessResponse(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def readiness_payload(self):

        return {
            "storybook_id": self.storybook_id,

            "story_version_id": self.version_id,

            "age_band": "4-6",

            "language_code": "en",

            "is_ready": True,

            "require_illustrations": False,

            "issues": [],

            "page_count": 4,

            "activity_count": 2,

            "page_word_counts": [
                15, 18, 14, 20
            ],

            "distinct_fact_count": 1,

            "fact_ids": [self.fact_id],

            "source_ids": [self.source_id],

            "checked_at": self.now,
        }

    def test_successful_readiness_response(self):

        response = StorybookReadinessResponse(
            **self.readiness_payload()
        )

        self.assertTrue(
            response.is_ready
        )

        self.assertEqual(
            response.issues,
            [],
        )

        self.assertTrue(
            response.requires_human_review
        )

    def test_failed_readiness_response(self):

        payload = self.readiness_payload()

        payload["is_ready"] = False

        payload["issues"] = [
            "Source permission expired."
        ]

        response = StorybookReadinessResponse(
            **payload
        )

        self.assertFalse(
            response.is_ready
        )

        self.assertEqual(
            len(response.issues),
            1,
        )

    def test_readiness_cannot_disable_human_review(
        self,
    ):

        payload = self.readiness_payload()

        payload["requires_human_review"] = (
            False
        )

        with self.assertRaises(
            ValidationError
        ):

            StorybookReadinessResponse(
                **payload
            )

    def test_readiness_optional_statistics(self):

        response = StorybookReadinessResponse(
            storybook_id=self.storybook_id,
            story_version_id=self.version_id,
            age_band="4-6",
            language_code="en",
            is_ready=False,
            require_illustrations=True,
            issues=["Missing illustrations."],
            checked_at=self.now,
        )

        self.assertIsNone(
            response.page_count
        )

        self.assertEqual(
            response.fact_ids,
            [],
        )


# ======================================================
# INTEGRITY RESPONSE TESTS
# ======================================================


class TestStorybookIntegrityResponse(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def integrity_payload(self):

        return {
            "story_version_id": self.version_id,

            "status": "approved",

            "approved_content_fingerprint": (
                "a" * 64
            ),

            "current_content_fingerprint": (
                "a" * 64
            ),

            "fingerprint_matches": True,

            "integrity_status": "verified",

            "checked_at": self.now,

            "message": (
                "Approved fingerprint matches."
            ),
        }

    def test_verified_integrity_response(self):

        response = StorybookIntegrityResponse(
            **self.integrity_payload()
        )

        self.assertTrue(
            response.fingerprint_matches
        )

    def test_fingerprint_mismatch_response(self):

        payload = self.integrity_payload()

        payload["current_content_fingerprint"] = (
            "b" * 64
        )

        payload["fingerprint_matches"] = False

        payload["integrity_status"] = "mismatch"

        response = StorybookIntegrityResponse(
            **payload
        )

        self.assertFalse(
            response.fingerprint_matches
        )

    def test_missing_approval_fingerprint_response(
        self,
    ):

        payload = self.integrity_payload()

        payload["status"] = "draft"

        payload["approved_content_fingerprint"] = (
            None
        )

        payload["integrity_status"] = (
            "missing_approval"
        )

        payload["fingerprint_matches"] = False

        response = StorybookIntegrityResponse(
            **payload
        )

        self.assertIsNone(
            response.approved_content_fingerprint
        )

    def test_invalid_integrity_status(self):

        payload = self.integrity_payload()

        payload["integrity_status"] = "unknown"

        with self.assertRaises(
            ValidationError
        ):

            StorybookIntegrityResponse(
                **payload
            )


# ======================================================
# LIFECYCLE RESPONSE TESTS
# ======================================================


class TestStorybookLifecycleResponse(
    StorybookResponseFixture,
    unittest.TestCase,
):

    def lifecycle_payload(self):

        return {
            "storybook_id": self.storybook_id,

            "story_version_id": self.version_id,

            "version_number": 1,

            "age_band": "4-6",

            "language_code": "en",

            "operation": "publish",

            "previous_status": "approved",

            "status": "published",

            "storybook_status": "published",

            "administrator_id": (
                self.administrator_id
            ),

            "performed_at": self.now.isoformat(),

            "replaced_version_id": None,
        }

    def test_successful_publication_response(self):

        response = StorybookLifecycleResponse(
            **self.lifecycle_payload()
        )

        self.assertEqual(
            response.status,
            "published",
        )

        self.assertIsInstance(
            response.performed_at,
            datetime,
        )

    def test_replacement_version_id_supported(self):

        payload = self.lifecycle_payload()

        replaced_version_id = uuid.uuid4()

        payload["replaced_version_id"] = str(
            replaced_version_id
        )

        response = StorybookLifecycleResponse(
            **payload
        )

        self.assertEqual(
            response.replaced_version_id,
            replaced_version_id,
        )

    def test_invalid_lifecycle_operation(self):

        payload = self.lifecycle_payload()

        payload["operation"] = "delete"

        with self.assertRaises(
            ValidationError
        ):

            StorybookLifecycleResponse(
                **payload
            )

    def test_invalid_lifecycle_status(self):

        payload = self.lifecycle_payload()

        payload["status"] = "unknown"

        with self.assertRaises(
            ValidationError
        ):

            StorybookLifecycleResponse(
                **payload
            )

    def test_missing_administrator_identity(self):

        payload = self.lifecycle_payload()

        payload.pop("administrator_id")

        with self.assertRaises(
            ValidationError
        ):

            StorybookLifecycleResponse(
                **payload
            )

    def test_lifecycle_response_json_serialization(
        self,
    ):

        response = StorybookLifecycleResponse(
            **self.lifecycle_payload()
        )

        serialized = response.model_dump(
            mode="json"
        )

        self.assertEqual(
            serialized["administrator_id"],
            str(self.administrator_id),
        )

        self.assertIsInstance(
            serialized["performed_at"],
            str,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)