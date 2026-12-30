import unittest
import uuid

from datetime import datetime, timezone

from sqlalchemy import (
    delete,
    event,
    select,
)

import test_storybook_lifecycle_postgres as lifecycle_tests

from app.models import (
    LearningCategory,
    Storybook,
    StoryVersion,
    KnowledgeFact,
)

from app.services.storybook_query import (
    StorybookQueryError,
    StorybookNotFoundError,
    StorybookVersionQueryNotFoundError,
    list_storybooks,
    get_storybook,
    list_storybook_versions,
    get_storybook_version,
    get_storybook_version_detail,
)

from app.test_database import (
    TestSessionLocal,
    verify_test_database,
)


class TestStorybookQueryPostgres(
    lifecycle_tests.TestStorybookLifecyclePostgres
):

    # ==================================================
    # QUERY HELPERS
    # ==================================================

    def query_detail(
        self,
        version_id,
    ):

        return get_storybook_version_detail(
            db=self.db,
            story_version_id=version_id,
        )

    def query_versions(
        self,
        storybook_id,
        **filters,
    ):

        return list_storybook_versions(
            db=self.db,
            storybook_id=storybook_id,
            **filters,
        )

    def create_additional_storybook(
        self,
        destination_id,
    ):
        """
        Create an isolated additional catalog record.

        A separate learning category is used because
        each destination-category combination must
        identify a unique storybook.
        """

        category_id = uuid.uuid4()

        storybook_id = uuid.uuid4()

        unique_suffix = uuid.uuid4().hex

        def cleanup():

            self.db.rollback()

            verify_test_database()

            with TestSessionLocal() as cleanup_db:

                cleanup_db.execute(
                    delete(Storybook)
                    .where(
                        Storybook.id == storybook_id
                    )
                )

                cleanup_db.execute(
                    delete(LearningCategory)
                    .where(
                        LearningCategory.id
                        == category_id
                    )
                )

                cleanup_db.commit()

        self.addCleanup(cleanup)

        category = LearningCategory(
            id=category_id,

            name=(
                f"Query Test {unique_suffix}"
            ),

            slug=(
                f"query-test-{unique_suffix}"
            ),

            description=(
                "Temporary integration test category."
            ),

            icon="book",
        )

        self.db.add(category)

        self.db.flush()

        storybook = Storybook(
            id=storybook_id,

            destination_id=destination_id,

            category_id=category_id,

            title="Additional Test Storybook",

            description=(
                "Used only for query integration tests."
            ),

            status="draft",
        )

        self.db.add(storybook)

        self.db.commit()

        return storybook_id, category_id

    def create_metadata_only_version(
        self,
        storybook_id,
        age_band,
        language_code,
        version_number=1,
    ):
        """
        Create a draft metadata fixture for testing
        query filters independently of AI generation.
        """

        version_id = uuid.uuid4()

        version = StoryVersion(
            id=version_id,

            storybook_id=storybook_id,

            age_band=age_band,

            language_code=language_code,

            version_number=version_number,

            title="Temporary Query Test Version",

            description=(
                "Metadata-only integration test fixture."
            ),

            status="draft",

            generated_at=datetime.now(
                timezone.utc
            ),
        )

        self.db.add(version)

        self.db.commit()

        return version_id

    # ==================================================
    # STORYBOOK CATALOG TESTS
    # ==================================================

    def test_query_actual_storybook_listing(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        result = list_storybooks(
            db=self.db,
            limit=50,
            offset=0,
        )

        returned_ids = {
            item["id"]
            for item in result["items"]
        }

        self.assertIn(
            version.storybook_id,
            returned_ids,
        )

        self.assertGreaterEqual(
            result["total"],
            1,
        )

    def test_query_destination_filter(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook = self.get_storybook(
            version.storybook_id
        )

        result = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
        )

        self.assertGreaterEqual(
            len(result["items"]),
            1,
        )

        for item in result["items"]:

            self.assertEqual(
                item["destination_id"],
                storybook.destination_id,
            )

    def test_query_category_filter(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook = self.get_storybook(
            version.storybook_id
        )

        self.create_additional_storybook(
            storybook.destination_id
        )

        result = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
            category_id=storybook.category_id,
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            storybook.id,
        )

    def test_query_storybook_status_filter(self):

        version_id = (
            self.create_published_version()
        )

        version = self.get_version(
            version_id
        )

        storybook = self.get_storybook(
            version.storybook_id
        )

        additional_id, _ = (
            self.create_additional_storybook(
                storybook.destination_id
            )
        )

        published_result = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
            status="published",
        )

        draft_result = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
            status="draft",
        )

        published_ids = {
            item["id"]
            for item in published_result["items"]
        }

        draft_ids = {
            item["id"]
            for item in draft_result["items"]
        }

        self.assertIn(
            storybook.id,
            published_ids,
        )

        self.assertIn(
            additional_id,
            draft_ids,
        )

        self.assertNotIn(
            additional_id,
            published_ids,
        )

    def test_query_actual_storybook_pagination(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook = self.get_storybook(
            version.storybook_id
        )

        second_id, _ = (
            self.create_additional_storybook(
                storybook.destination_id
            )
        )

        third_id, _ = (
            self.create_additional_storybook(
                storybook.destination_id
            )
        )

        first_page = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
            limit=2,
            offset=0,
        )

        second_page = list_storybooks(
            db=self.db,
            destination_id=(
                storybook.destination_id
            ),
            limit=2,
            offset=2,
        )

        self.assertEqual(
            first_page["total"],
            3,
        )

        self.assertEqual(
            len(first_page["items"]),
            2,
        )

        self.assertTrue(
            first_page["has_more"]
        )

        self.assertEqual(
            len(second_page["items"]),
            1,
        )

        self.assertFalse(
            second_page["has_more"]
        )

        returned_ids = {
            item["id"]
            for item in (
                first_page["items"]
                + second_page["items"]
            )
        }

        self.assertEqual(
            returned_ids,
            {
                storybook.id,
                second_id,
                third_id,
            },
        )

    def test_query_empty_filter_results(self):

        self.create_draft()

        result = list_storybooks(
            db=self.db,
            destination_id=uuid.uuid4(),
        )

        self.assertEqual(
            result["total"],
            0,
        )

        self.assertEqual(
            result["items"],
            [],
        )

        self.assertFalse(
            result["has_more"]
        )

    # ==================================================
    # INDIVIDUAL RECORD RETRIEVAL
    # ==================================================

    def test_query_get_actual_storybook(self):

        version_id = self.create_draft()

        version = self.get_version(
            version_id
        )

        storybook = get_storybook(
            db=self.db,
            storybook_id=version.storybook_id,
        )

        self.assertIsNotNone(storybook)

        self.assertEqual(
            storybook.id,
            version.storybook_id,
        )

    def test_query_nonexistent_storybook(self):

        with self.assertRaises(
            StorybookNotFoundError
        ):

            get_storybook(
                db=self.db,
                storybook_id=uuid.uuid4(),
            )

    def test_query_get_actual_version(self):

        version_id = self.create_draft()

        version = get_storybook_version(
            db=self.db,
            story_version_id=version_id,
        )

        self.assertEqual(
            version.id,
            version_id,
        )

        self.assertEqual(
            version.status,
            "draft",
        )

    def test_query_nonexistent_version(self):

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            self.query_detail(
                uuid.uuid4()
            )

    # ==================================================
    # VERSION FILTERING AND PAGINATION
    # ==================================================

    def test_query_actual_version_listing(self):

        first_id = self.create_draft()

        second_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        result = self.query_versions(
            first.storybook_id,
        )

        returned_ids = {
            item["id"]
            for item in result["items"]
        }

        self.assertEqual(
            result["total"],
            2,
        )

        self.assertEqual(
            returned_ids,
            {
                first_id,
                second_id,
            },
        )

    def test_query_versions_newest_first(self):

        first_id = self.create_draft()

        second_id = self.create_draft()

        third_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        result = self.query_versions(
            first.storybook_id
        )

        self.assertEqual(
            [
                item["id"]
                for item in result["items"]
            ],
            [
                third_id,
                second_id,
                first_id,
            ],
        )

    def test_query_actual_version_pagination(self):

        first_id = self.create_draft()

        second_id = self.create_draft()

        third_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        page_one = self.query_versions(
            first.storybook_id,
            limit=2,
            offset=0,
        )

        page_two = self.query_versions(
            first.storybook_id,
            limit=2,
            offset=2,
        )

        self.assertEqual(
            page_one["total"],
            3,
        )

        self.assertEqual(
            len(page_one["items"]),
            2,
        )

        self.assertTrue(
            page_one["has_more"]
        )

        self.assertEqual(
            len(page_two["items"]),
            1,
        )

        self.assertFalse(
            page_two["has_more"]
        )

        returned_ids = {
            item["id"]
            for item in (
                page_one["items"]
                + page_two["items"]
            )
        }

        self.assertEqual(
            returned_ids,
            {
                first_id,
                second_id,
                third_id,
            },
        )

    def test_query_version_age_band_filter(self):

        first_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        second_id = (
            self.create_metadata_only_version(
                storybook_id=first.storybook_id,
                age_band="7-8",
                language_code="en",
            )
        )

        result = self.query_versions(
            first.storybook_id,
            age_band="7-8",
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            second_id,
        )

    def test_query_version_language_filter(self):

        first_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        second_id = (
            self.create_metadata_only_version(
                storybook_id=first.storybook_id,
                age_band="4-6",
                language_code="hi",
            )
        )

        result = self.query_versions(
            first.storybook_id,
            language_code="hi",
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            second_id,
        )

    def test_query_combined_version_filters(self):

        first_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        self.create_metadata_only_version(
            storybook_id=first.storybook_id,
            age_band="7-8",
            language_code="hi",
        )

        result = self.query_versions(
            first.storybook_id,
            age_band="4-6",
            language_code="en",
            status="draft",
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            first_id,
        )

    def test_query_version_parent_isolation(self):

        first_id = self.create_draft()

        first = self.get_version(
            first_id
        )

        storybook = self.get_storybook(
            first.storybook_id
        )

        other_storybook_id, _ = (
            self.create_additional_storybook(
                storybook.destination_id
            )
        )

        other_version_id = (
            self.create_metadata_only_version(
                storybook_id=other_storybook_id,
                age_band="4-6",
                language_code="en",
            )
        )

        result = self.query_versions(
            storybook.id
        )

        returned_ids = {
            item["id"]
            for item in result["items"]
        }

        self.assertIn(
            first_id,
            returned_ids,
        )

        self.assertNotIn(
            other_version_id,
            returned_ids,
        )

    # ==================================================
    # NESTED CONTENT DETAILS
    # ==================================================

    def test_query_complete_persisted_detail(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        self.assertEqual(
            detail["id"],
            version_id,
        )

        self.assertGreater(
            len(detail["pages"]),
            0,
        )

        self.assertGreater(
            len(detail["activities"]),
            0,
        )

        self.assertGreater(
            len(detail["source_references"]),
            0,
        )

    def test_query_persisted_page_order(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        page_numbers = [
            page["page_number"]
            for page in detail["pages"]
        ]

        self.assertEqual(
            page_numbers,
            list(
                range(
                    1,
                    len(page_numbers) + 1,
                )
            ),
        )

    def test_query_persisted_activity_order(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        sequences = [
            activity["sequence"]
            for activity in detail["activities"]
        ]

        self.assertEqual(
            sequences,
            sorted(sequences),
        )

    def test_query_persisted_fact_evidence(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        for page in detail["pages"]:

            self.assertGreater(
                len(page["fact_references"]),
                0,
            )

            for reference in page[
                "fact_references"
            ]:

                knowledge_fact = self.db.get(
                    KnowledgeFact,
                    reference["knowledge_fact_id"],
                )

                self.assertIsNotNone(
                    knowledge_fact
                )

                self.assertEqual(
                    reference["fact"]["fact_text"],
                    knowledge_fact.fact_text,
                )

                self.assertEqual(
                    reference["fact"][
                        "evidence_excerpt"
                    ],
                    knowledge_fact.evidence_excerpt,
                )

                self.assertEqual(
                    reference["story_page_id"],
                    page["id"],
                )

    def test_query_persisted_activity_fact_references(
        self,
    ):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        for activity in detail["activities"]:

            self.assertIn(
                "question",
                activity["content"],
            )

            self.assertIn(
                "correct_option_index",
                activity["content"],
            )

            self.assertGreater(
                len(activity["fact_references"]),
                0,
            )

            for reference in activity[
                "fact_references"
            ]:

                self.assertEqual(
                    reference["story_activity_id"],
                    activity["id"],
                )

                self.assertIsNone(
                    reference["story_page_id"]
                )

    def test_query_persisted_source_snapshots(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        for reference in detail[
            "source_references"
        ]:

            self.assertEqual(
                reference["story_version_id"],
                version_id,
            )

            self.assertIsNone(
                reference["story_page_id"]
            )

            self.assertTrue(
                reference["publisher_snapshot"]
            )

            self.assertTrue(
                reference["source_url_snapshot"]
            )

            self.assertTrue(
                reference["license_name_snapshot"]
            )

    def test_query_page_source_isolation(self):

        version_id = self.create_draft()

        detail = self.query_detail(
            version_id
        )

        for page in detail["pages"]:

            self.assertGreater(
                len(page["source_references"]),
                0,
            )

            for source in page[
                "source_references"
            ]:

                self.assertEqual(
                    source["story_page_id"],
                    page["id"],
                )

                self.assertIsNone(
                    source["story_version_id"]
                )

    def test_query_content_isolation_between_versions(
        self,
    ):

        first_id = self.create_draft()

        second_id = self.create_draft()

        first_detail = self.query_detail(
            first_id
        )

        second_detail = self.query_detail(
            second_id
        )

        first_page_ids = {
            page["id"]
            for page in first_detail["pages"]
        }

        second_page_ids = {
            page["id"]
            for page in second_detail["pages"]
        }

        self.assertTrue(
            first_page_ids.isdisjoint(
                second_page_ids
            )
        )

        for page in first_detail["pages"]:

            self.assertEqual(
                page["story_version_id"],
                first_id,
            )

        for page in second_detail["pages"]:

            self.assertEqual(
                page["story_version_id"],
                second_id,
            )

    # ==================================================
    # LIFECYCLE VISIBILITY
    # ==================================================

    def test_query_published_version_visible(self):

        version_id = (
            self.create_published_version()
        )

        detail = self.query_detail(
            version_id
        )

        self.assertEqual(
            detail["status"],
            "published",
        )

        self.assertEqual(
            detail["published_by"],
            self.administrator_id,
        )

        self.assertIsNotNone(
            detail[
                "approved_content_fingerprint"
            ]
        )

    def test_query_withdrawn_version_visible(self):

        version_id = (
            self.create_published_version()
        )

        self.withdraw_version(
            version_id
        )

        detail = self.query_detail(
            version_id
        )

        self.assertEqual(
            detail["status"],
            "withdrawn",
        )

        self.assertIsNotNone(
            detail["withdrawn_at"]
        )

        self.assertGreater(
            len(detail["pages"]),
            0,
        )

    def test_query_lifecycle_status_filters(self):

        published_id = (
            self.create_published_version()
        )

        draft_id = self.create_draft()

        self.withdraw_version(
            published_id
        )

        version = self.get_version(
            draft_id
        )

        withdrawn_result = (
            self.query_versions(
                version.storybook_id,
                status="withdrawn",
            )
        )

        draft_result = self.query_versions(
            version.storybook_id,
            status="draft",
        )

        self.assertEqual(
            withdrawn_result["items"][0]["id"],
            published_id,
        )

        self.assertEqual(
            draft_result["items"][0]["id"],
            draft_id,
        )

    # ==================================================
    # ACTUAL SQL QUERY EFFICIENCY
    # ==================================================

    def test_query_actual_sql_statement_count(self):

        version_id = self.create_draft()

        # Ensure earlier fixture operations do not
        # influence the query measurement.

        self.db.rollback()

        self.db.expire_all()

        connection = self.db.connection()

        statements = []

        def capture_statement(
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
            capture_statement,
        )

        try:

            result = self.query_detail(
                version_id
            )

        finally:

            event.remove(
                connection,
                "before_cursor_execute",
                capture_statement,
            )

        self.assertGreater(
            len(result["pages"]),
            0,
        )

        select_statements = [
            statement
            for statement in statements
            if statement.upper().startswith(
                "SELECT"
            )
        ]

        self.assertEqual(
            len(select_statements),
            6,
            msg="\n".join(statements),
        )

        self.assertEqual(
            len(statements),
            len(select_statements),
        )

    def test_query_read_only_database_behavior(self):

        version_id = self.create_draft()

        before = self.get_version(
            version_id
        )

        previous_status = before.status

        previous_title = before.title

        previous_fingerprint = (
            before.approved_content_fingerprint
        )

        self.query_detail(
            version_id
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

        self.db.rollback()

        with TestSessionLocal() as verification_db:

            after = verification_db.get(
                StoryVersion,
                version_id,
            )

            self.assertEqual(
                after.status,
                previous_status,
            )

            self.assertEqual(
                after.title,
                previous_title,
            )

            self.assertEqual(
                after.approved_content_fingerprint,
                previous_fingerprint,
            )

    # ==================================================
    # INVALID QUERY VALIDATION
    # ==================================================

    def test_query_invalid_database_filter(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybooks(
                db=self.db,
                status="invalid",
            )

    def test_query_invalid_database_pagination(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybooks(
                db=self.db,
                limit=101,
            )


if __name__ == "__main__":

    print(
        "\nAdministrator storybook query database:",
        verify_test_database(),
    )

    unittest.main(verbosity=2)