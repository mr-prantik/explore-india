import unittest
import uuid

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from sqlalchemy import (
    event,
    select,
    update,
)

import test_storybook_lifecycle_postgres as lifecycle_tests

from app.models import (
    KnowledgeFact,
    StoryVersion,
    StoryPage,
    StoryFact,
)

from app.schemas.admin_storybook import (
    StorybookReadinessResponse,
    StorybookIntegrityResponse,
)

from app.services.admin_storybook_diagnostics import (
    get_storybook_readiness_report,
    get_storybook_integrity_report,
)

from app.services.storybook_query import (
    StorybookVersionQueryNotFoundError,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


class TestAdminStorybookDiagnosticsPostgres(
    lifecycle_tests.TestStorybookLifecyclePostgres
):

    # ==================================================
    # DIAGNOSTIC HELPERS
    # ==================================================

    def readiness_report(
        self,
        version_id,
        require_illustrations=False,
    ):

        return get_storybook_readiness_report(
            db=self.db,

            story_version_id=version_id,

            require_illustrations=(
                require_illustrations
            ),
        )

    def integrity_report(
        self,
        version_id,
    ):

        return get_storybook_integrity_report(
            db=self.db,

            story_version_id=version_id,
        )

    def get_first_page(
        self,
        version_id,
    ):

        return self.db.execute(
            select(StoryPage)
            .where(
                StoryPage.story_version_id
                == version_id
            )
            .order_by(
                StoryPage.page_number
            )
            .limit(1)
        ).scalar_one()

    def modify_diagnostic_record(
        self,
        model,
        record_id,
        **changes,
    ):

        self.db.execute(
            update(model)
            .where(
                model.id == record_id
            )
            .values(**changes)
        )

        self.db.commit()

        self.db.expire_all()

    # ==================================================
    # READINESS REPORT TESTS
    # ==================================================

    def test_diagnostics_valid_draft_readiness(self):

        version_id = self.create_draft()

        report = self.readiness_report(
            version_id
        )

        self.assertEqual(
            report["story_version_id"],
            version_id,
        )

        self.assertTrue(
            report["is_ready"]
        )

        self.assertEqual(
            report["issues"],
            [],
        )

        self.assertGreater(
            report["page_count"],
            0,
        )

        self.assertGreater(
            report["activity_count"],
            0,
        )

        self.assertGreater(
            len(report["fact_ids"]),
            0,
        )

        self.assertGreater(
            len(report["source_ids"]),
            0,
        )

        self.assertTrue(
            report["requires_human_review"]
        )

    def test_diagnostics_readiness_schema_compatibility(
        self,
    ):

        version_id = self.create_draft()

        result = self.readiness_report(
            version_id
        )

        response = (
            StorybookReadinessResponse
            .model_validate(result)
        )

        self.assertTrue(
            response.is_ready
        )

        self.assertEqual(
            response.story_version_id,
            version_id,
        )

    def test_diagnostics_illustrations_optional(
        self,
    ):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        report = self.readiness_report(
            version_id,

            require_illustrations=False,
        )

        self.assertTrue(
            report["is_ready"]
        )

        self.assertFalse(
            report["require_illustrations"]
        )

    def test_diagnostics_missing_required_illustrations(
        self,
    ):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        report = self.readiness_report(
            version_id,

            require_illustrations=True,
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertTrue(
            report["require_illustrations"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    def test_diagnostics_readiness_after_illustrations_added(
        self,
    ):

        version_id = self.create_draft(
            include_illustrations=False,
        )

        initial_report = (
            self.readiness_report(
                version_id,

                require_illustrations=True,
            )
        )

        self.assertFalse(
            initial_report["is_ready"]
        )

        self.add_test_illustrations(
            version_id
        )

        updated_report = (
            self.readiness_report(
                version_id,

                require_illustrations=True,
            )
        )

        self.assertTrue(
            updated_report["is_ready"]
        )

        self.assertEqual(
            updated_report["issues"],
            [],
        )

    # ==================================================
    # SOURCE AND KNOWLEDGE FAILURES
    # ==================================================

    def test_diagnostics_revoked_source(self):

        version_id = self.create_draft()

        self.modify_source(
            version_id,

            verification_status="rejected",
        )

        report = self.readiness_report(
            version_id
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    def test_diagnostics_expired_source_permissions(
        self,
    ):

        version_id = self.create_draft()

        self.modify_source(
            version_id,

            permission_expires_at=(
                datetime.now(timezone.utc)
                - timedelta(days=1)
            ),
        )

        report = self.readiness_report(
            version_id
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    def test_diagnostics_revoked_adaptation_permission(
        self,
    ):

        version_id = self.create_draft()

        self.modify_source(
            version_id,

            educational_adaptation_allowed=False,
        )

        report = self.readiness_report(
            version_id
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    def test_diagnostics_rejected_knowledge_fact(
        self,
    ):

        version_id = self.create_draft()

        page = self.get_first_page(
            version_id
        )

        reference = self.db.execute(
            select(StoryFact)
            .where(
                StoryFact.story_page_id
                == page.id
            )
            .limit(1)
        ).scalar_one()

        self.modify_diagnostic_record(
            KnowledgeFact,

            reference.knowledge_fact_id,

            review_status="rejected",
        )

        report = self.readiness_report(
            version_id
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    # ==================================================
    # STRUCTURED CONTENT VALIDATION
    # ==================================================

    def test_diagnostics_excessive_page_word_count(
        self,
    ):

        version_id = self.create_draft()

        page = self.get_first_page(
            version_id
        )

        self.modify_diagnostic_record(
            StoryPage,

            page.id,

            page_text="explorer " * 150,
        )

        report = self.readiness_report(
            version_id
        )

        self.assertFalse(
            report["is_ready"]
        )

        self.assertGreater(
            len(report["issues"]),
            0,
        )

    def test_diagnostics_readiness_missing_version(
        self,
    ):

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            self.readiness_report(
                uuid.uuid4()
            )

    # ==================================================
    # INTEGRITY REPORT TESTS
    # ==================================================

    def test_diagnostics_draft_missing_approval(
        self,
    ):

        version_id = self.create_draft()

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["status"],
            "draft",
        )

        self.assertEqual(
            report["integrity_status"],
            "missing_approval",
        )

        self.assertIsNone(
            report[
                "approved_content_fingerprint"
            ]
        )

        self.assertEqual(
            len(
                report[
                    "current_content_fingerprint"
                ]
            ),
            64,
        )

        self.assertFalse(
            report["fingerprint_matches"]
        )

    def test_diagnostics_approved_content_integrity(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["status"],
            "approved",
        )

        self.assertEqual(
            report["integrity_status"],
            "verified",
        )

        self.assertTrue(
            report["fingerprint_matches"]
        )

        self.assertEqual(
            report[
                "approved_content_fingerprint"
            ],

            report[
                "current_content_fingerprint"
            ],
        )

    def test_diagnostics_integrity_schema_compatibility(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        result = self.integrity_report(
            version_id
        )

        response = (
            StorybookIntegrityResponse
            .model_validate(result)
        )

        self.assertEqual(
            response.integrity_status,
            "verified",
        )

        self.assertTrue(
            response.fingerprint_matches
        )

    def test_diagnostics_modified_approved_page(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        page = self.get_first_page(
            version_id
        )

        self.modify_diagnostic_record(
            StoryPage,

            page.id,

            page_text=(
                page.page_text + "!"
            ),
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["integrity_status"],
            "mismatch",
        )

        self.assertFalse(
            report["fingerprint_matches"]
        )

        self.assertNotEqual(
            report[
                "approved_content_fingerprint"
            ],

            report[
                "current_content_fingerprint"
            ],
        )

    def test_diagnostics_modified_illustration(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        page = self.get_first_page(
            version_id
        )

        self.modify_diagnostic_record(
            StoryPage,

            page.id,

            illustration_url=(
                "https://example.com/"
                "changed-after-approval.png"
            ),
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["integrity_status"],
            "mismatch",
        )

        self.assertFalse(
            report["fingerprint_matches"]
        )

    def test_diagnostics_missing_approved_fingerprint(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        self.modify_diagnostic_record(
            StoryVersion,

            version_id,

            approved_content_fingerprint=None,
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["status"],
            "approved",
        )

        self.assertEqual(
            report["integrity_status"],
            "missing_approval",
        )

        self.assertFalse(
            report["fingerprint_matches"]
        )

    def test_diagnostics_malformed_stored_fingerprint(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        self.modify_diagnostic_record(
            StoryVersion,

            version_id,

            approved_content_fingerprint=(
                "not-a-valid-fingerprint"
            ),
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["integrity_status"],
            "invalid_content",
        )

        self.assertFalse(
            report["fingerprint_matches"]
        )

    def test_diagnostics_integrity_missing_version(
        self,
    ):

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            self.integrity_report(
                uuid.uuid4()
            )

    # ==================================================
    # LIFECYCLE DIAGNOSTICS
    # ==================================================

    def test_diagnostics_published_version_integrity(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["status"],
            "published",
        )

        self.assertEqual(
            report["integrity_status"],
            "verified",
        )

        self.assertTrue(
            report["fingerprint_matches"]
        )

    def test_diagnostics_withdrawn_version_integrity(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        self.withdraw_version(
            version_id
        )

        report = self.integrity_report(
            version_id
        )

        self.assertEqual(
            report["status"],
            "withdrawn",
        )

        self.assertEqual(
            report["integrity_status"],
            "verified",
        )

        self.assertTrue(
            report["fingerprint_matches"]
        )

    def test_diagnostics_integrity_does_not_imply_readiness(
        self,
    ):

        version_id = (
            self.create_published_version()
        )

        # Content remains unchanged, but the
        # supporting source is no longer eligible.

        self.modify_source(
            version_id,

            verification_status="rejected",
        )

        integrity = self.integrity_report(
            version_id
        )

        readiness = self.readiness_report(
            version_id,

            require_illustrations=True,
        )

        self.assertTrue(
            integrity["fingerprint_matches"]
        )

        self.assertEqual(
            integrity["integrity_status"],
            "verified",
        )

        self.assertFalse(
            readiness["is_ready"]
        )

        self.assertGreater(
            len(readiness["issues"]),
            0,
        )

    # ==================================================
    # DATABASE READ-ONLY BEHAVIOR
    # ==================================================

    def test_diagnostics_actual_read_only_queries(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        self.db.rollback()

        self.db.expire_all()

        connection = self.db.connection()

        statements = []

        def capture_sql(
            conn,

            cursor,

            statement,

            parameters,

            context,

            executemany,
        ):

            statements.append(
                statement.strip()
            )

        event.listen(
            connection,

            "before_cursor_execute",

            capture_sql,
        )

        try:

            readiness = (
                self.readiness_report(
                    version_id,

                    require_illustrations=True,
                )
            )

            integrity = (
                self.integrity_report(
                    version_id
                )
            )

        finally:

            event.remove(
                connection,

                "before_cursor_execute",

                capture_sql,
            )

        self.assertTrue(
            readiness["is_ready"]
        )

        self.assertTrue(
            integrity["fingerprint_matches"]
        )

        self.assertGreater(
            len(statements),
            0,
        )

        for statement in statements:

            self.assertTrue(
                statement.upper().startswith(
                    "SELECT"
                ),

                msg=statement,
            )

        self.assertEqual(
            len(self.db.new),
            0,
        )

        self.assertEqual(
            len(self.db.dirty),
            0,
        )

        self.assertEqual(
            len(self.db.deleted),
            0,
        )

    def test_diagnostics_preserves_lifecycle_metadata(
        self,
    ):

        version_id = (
            self.create_approved_version()
        )

        version = self.get_version(
            version_id
        )

        previous_status = version.status

        previous_reviewed_at = (
            version.reviewed_at
        )

        previous_reviewed_by = (
            version.reviewed_by
        )

        previous_fingerprint = (
            version.approved_content_fingerprint
        )

        self.readiness_report(
            version_id,

            require_illustrations=True,
        )

        self.integrity_report(
            version_id
        )

        self.db.rollback()

        with TestSessionLocal() as verification_db:

            current = verification_db.get(
                StoryVersion,

                version_id,
            )

            self.assertEqual(
                current.status,
                previous_status,
            )

            self.assertEqual(
                current.reviewed_at,
                previous_reviewed_at,
            )

            self.assertEqual(
                current.reviewed_by,
                previous_reviewed_by,
            )

            self.assertEqual(
                current.approved_content_fingerprint,
                previous_fingerprint,
            )

            self.assertIsNone(
                current.published_at
            )


if __name__ == "__main__":

    print(
        "\nAdministrator storybook diagnostics database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)