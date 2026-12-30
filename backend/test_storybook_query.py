import unittest
import uuid

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models import (
    Storybook,
    StoryVersion,
)

from app.services.storybook_query import (
    StorybookQueryError,
    StorybookNotFoundError,
    StorybookVersionQueryNotFoundError,
    validate_pagination,
    list_storybooks,
    get_storybook,
    list_storybook_versions,
    get_storybook_version,
    get_storybook_version_detail,
)

import test_admin_storybook_schema as schema_tests


# ======================================================
# MOCK RESULT HELPERS
# ======================================================


def scalar_result(value):

    result = MagicMock()

    result.scalar_one.return_value = value

    return result


def records_result(records):

    result = MagicMock()

    result.scalars.return_value.all.return_value = (
        records
    )

    return result


def rows_result(rows):

    result = MagicMock()

    result.all.return_value = rows

    return result


# ======================================================
# PAGINATION VALIDATION
# ======================================================


class TestStorybookQueryPagination(unittest.TestCase):

    def test_valid_default_pagination(self):

        validate_pagination(
            limit=50,
            offset=0,
        )

    def test_valid_pagination_boundaries(self):

        validate_pagination(
            limit=1,
            offset=0,
        )

        validate_pagination(
            limit=100,
            offset=1000,
        )

    def test_invalid_pagination_limits(self):

        invalid_limits = [
            -1,
            0,
            101,
            1000,
            None,
            "50",
            1.5,
            True,
        ]

        for limit in invalid_limits:

            with self.subTest(limit=limit):

                with self.assertRaises(
                    StorybookQueryError
                ):

                    validate_pagination(
                        limit=limit,
                        offset=0,
                    )

    def test_invalid_pagination_offsets(self):

        invalid_offsets = [
            -1,
            -100,
            None,
            "0",
            1.5,
            False,
        ]

        for offset in invalid_offsets:

            with self.subTest(offset=offset):

                with self.assertRaises(
                    StorybookQueryError
                ):

                    validate_pagination(
                        limit=50,
                        offset=offset,
                    )


# ======================================================
# STORYBOOK LISTING TESTS
# ======================================================


class TestStorybookListing(
    schema_tests.StorybookResponseFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.db = MagicMock()

        self.storybook_record = SimpleNamespace(
            **self.storybook
        )

    def configure_results(
        self,
        total,
        records,
    ):

        self.db.execute.side_effect = [
            scalar_result(total),
            records_result(records),
        ]

    def test_empty_storybook_list(self):

        self.configure_results(
            total=0,
            records=[],
        )

        result = list_storybooks(
            self.db
        )

        self.assertEqual(
            result,
            {
                "items": [],
                "total": 0,
                "limit": 50,
                "offset": 0,
                "has_more": False,
            },
        )

    def test_successful_storybook_listing(self):

        self.configure_results(
            total=1,
            records=[
                self.storybook_record
            ],
        )

        result = list_storybooks(
            self.db
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            len(result["items"]),
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            self.storybook_id,
        )

    def test_storybook_pagination_has_more(self):

        self.configure_results(
            total=5,
            records=[
                self.storybook_record
            ],
        )

        result = list_storybooks(
            db=self.db,
            limit=1,
            offset=0,
        )

        self.assertTrue(
            result["has_more"]
        )

        self.assertEqual(
            result["limit"],
            1,
        )

    def test_storybook_last_page(self):

        self.configure_results(
            total=5,
            records=[
                self.storybook_record
            ],
        )

        result = list_storybooks(
            db=self.db,
            limit=1,
            offset=4,
        )

        self.assertFalse(
            result["has_more"]
        )

    def test_storybook_offset_beyond_total(self):

        self.configure_results(
            total=2,
            records=[],
        )

        result = list_storybooks(
            db=self.db,
            limit=10,
            offset=20,
        )

        self.assertEqual(
            result["items"],
            [],
        )

        self.assertEqual(
            result["total"],
            2,
        )

        self.assertFalse(
            result["has_more"]
        )

    def test_storybook_combined_filters(self):

        self.configure_results(
            total=1,
            records=[
                self.storybook_record
            ],
        )

        list_storybooks(
            db=self.db,
            destination_id=self.destination_id,
            category_id=self.category_id,
            status="draft",
        )

        count_statement = (
            self.db.execute.call_args_list[0]
            .args[0]
        )

        listing_statement = (
            self.db.execute.call_args_list[1]
            .args[0]
        )

        for statement in (
            count_statement,
            listing_statement,
        ):

            parameters = (
                statement.whereclause
                .compile()
                .params
            )

            values = list(
                parameters.values()
            )

            self.assertIn(
                self.destination_id,
                values,
            )

            self.assertIn(
                self.category_id,
                values,
            )

            self.assertIn(
                "draft",
                values,
            )

    def test_storybook_invalid_status(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybooks(
                db=self.db,
                status="approved",
            )

        self.db.execute.assert_not_called()

    def test_storybook_invalid_pagination(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybooks(
                db=self.db,
                limit=101,
            )

        self.db.execute.assert_not_called()

    def test_storybook_listing_deterministic_order(self):

        self.configure_results(
            total=1,
            records=[
                self.storybook_record
            ],
        )

        list_storybooks(
            db=self.db
        )

        statement = (
            self.db.execute.call_args_list[1]
            .args[0]
        )

        sql = str(statement)

        self.assertIn(
            "ORDER BY storybooks.created_at DESC",
            sql,
        )

        self.assertIn(
            "storybooks.id DESC",
            sql,
        )

    def test_storybook_listing_read_only(self):

        self.configure_results(
            total=1,
            records=[
                self.storybook_record
            ],
        )

        list_storybooks(
            db=self.db
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.flush.assert_not_called()


# ======================================================
# INDIVIDUAL RECORD LOOKUPS
# ======================================================


class TestStorybookRecordLookup(
    schema_tests.StorybookResponseFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.db = MagicMock()

        self.storybook_record = SimpleNamespace(
            **self.storybook
        )

        self.version_record = SimpleNamespace(
            **self.version
        )

    def test_get_existing_storybook(self):

        self.db.get.return_value = (
            self.storybook_record
        )

        result = get_storybook(
            db=self.db,
            storybook_id=self.storybook_id,
        )

        self.assertEqual(
            result.id,
            self.storybook_id,
        )

        self.db.get.assert_called_once_with(
            Storybook,
            self.storybook_id,
            populate_existing=True,
        )

    def test_get_missing_storybook(self):

        self.db.get.return_value = None

        with self.assertRaises(
            StorybookNotFoundError
        ):

            get_storybook(
                db=self.db,
                storybook_id=uuid.uuid4(),
            )

    def test_get_existing_version(self):

        self.db.get.return_value = (
            self.version_record
        )

        result = get_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
        )

        self.assertEqual(
            result.id,
            self.version_id,
        )

        self.db.get.assert_called_once_with(
            StoryVersion,
            self.version_id,
            populate_existing=True,
        )

    def test_get_missing_version(self):

        self.db.get.return_value = None

        with self.assertRaises(
            StorybookVersionQueryNotFoundError
        ):

            get_storybook_version(
                db=self.db,
                story_version_id=uuid.uuid4(),
            )

    def test_record_lookup_read_only(self):

        self.db.get.return_value = (
            self.version_record
        )

        get_storybook_version(
            db=self.db,
            story_version_id=self.version_id,
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.flush.assert_not_called()


# ======================================================
# VERSION LISTING TESTS
# ======================================================


class TestStorybookVersionListing(
    schema_tests.StorybookResponseFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.db = MagicMock()

        self.storybook_record = SimpleNamespace(
            **self.storybook
        )

        self.version_record = SimpleNamespace(
            **self.version
        )

        self.db.get.return_value = (
            self.storybook_record
        )

    def configure_results(
        self,
        total,
        records,
    ):

        self.db.execute.side_effect = [
            scalar_result(total),
            records_result(records),
        ]

    def test_successful_version_listing(self):

        self.configure_results(
            total=1,
            records=[
                self.version_record
            ],
        )

        result = list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
        )

        self.assertEqual(
            result["total"],
            1,
        )

        self.assertEqual(
            result["items"][0]["id"],
            self.version_id,
        )

    def test_empty_version_listing(self):

        self.configure_results(
            total=0,
            records=[],
        )

        result = list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
        )

        self.assertEqual(
            result["items"],
            [],
        )

        self.assertFalse(
            result["has_more"]
        )

    def test_missing_parent_storybook(self):

        self.db.get.return_value = None

        with self.assertRaises(
            StorybookNotFoundError
        ):

            list_storybook_versions(
                db=self.db,
                storybook_id=uuid.uuid4(),
            )

        self.db.execute.assert_not_called()

    def test_version_combined_filters(self):

        self.configure_results(
            total=1,
            records=[
                self.version_record
            ],
        )

        list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
            age_band="4-6",
            language_code="en",
            status="draft",
        )

        for call in (
            self.db.execute.call_args_list
        ):

            statement = call.args[0]

            parameters = (
                statement.whereclause
                .compile()
                .params
            )

            values = list(
                parameters.values()
            )

            self.assertIn(
                self.storybook_id,
                values,
            )

            self.assertIn(
                "4-6",
                values,
            )

            self.assertIn(
                "en",
                values,
            )

            self.assertIn(
                "draft",
                values,
            )

    def test_version_invalid_age_band(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybook_versions(
                db=self.db,
                storybook_id=self.storybook_id,
                age_band="11-14",
            )

        self.db.get.assert_not_called()

        self.db.execute.assert_not_called()

    def test_version_invalid_language_codes(self):

        for language in (
            "",
            "   ",
            "x" * 11,
            123,
        ):

            with self.subTest(
                language=language
            ):

                with self.assertRaises(
                    StorybookQueryError
                ):

                    list_storybook_versions(
                        db=self.db,
                        storybook_id=self.storybook_id,
                        language_code=language,
                    )

        self.db.get.assert_not_called()

    def test_version_language_code_normalization(self):

        self.configure_results(
            total=0,
            records=[],
        )

        list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
            language_code="  en  ",
        )

        statement = (
            self.db.execute.call_args_list[0]
            .args[0]
        )

        values = list(
            statement.whereclause
            .compile()
            .params
            .values()
        )

        self.assertIn(
            "en",
            values,
        )

        self.assertNotIn(
            "  en  ",
            values,
        )

    def test_version_invalid_status(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybook_versions(
                db=self.db,
                storybook_id=self.storybook_id,
                status="unknown",
            )

        self.db.get.assert_not_called()

    def test_version_invalid_pagination(self):

        with self.assertRaises(
            StorybookQueryError
        ):

            list_storybook_versions(
                db=self.db,
                storybook_id=self.storybook_id,
                offset=-1,
            )

        self.db.get.assert_not_called()

    def test_version_pagination_has_more(self):

        self.configure_results(
            total=3,
            records=[
                self.version_record
            ],
        )

        result = list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
            limit=1,
        )

        self.assertTrue(
            result["has_more"]
        )

    def test_version_listing_order(self):

        self.configure_results(
            total=1,
            records=[
                self.version_record
            ],
        )

        list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
        )

        statement = (
            self.db.execute.call_args_list[1]
            .args[0]
        )

        sql = str(statement)

        self.assertIn(
            "story_versions.created_at DESC",
            sql,
        )

        self.assertIn(
            "story_versions.version_number DESC",
            sql,
        )

        self.assertIn(
            "story_versions.id DESC",
            sql,
        )

    def test_version_listing_read_only(self):

        self.configure_results(
            total=1,
            records=[
                self.version_record
            ],
        )

        list_storybook_versions(
            db=self.db,
            storybook_id=self.storybook_id,
        )

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.flush.assert_not_called()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()


# ======================================================
# COMPLETE VERSION DETAIL TESTS
# ======================================================


class TestStorybookVersionDetail(
    schema_tests.StorybookResponseFixture,
    unittest.TestCase,
):

    def setUp(self):

        super().setUp()

        self.db = MagicMock()

        self.storybook_record = SimpleNamespace(
            **self.storybook
        )

        self.version_record = SimpleNamespace(
            **self.version
        )

        self.page_record = SimpleNamespace(
            **self.page
        )

        self.activity_record = SimpleNamespace(
            **self.activity
        )

        self.fact_record = SimpleNamespace(
            **self.fact
        )

        self.page_fact_record = SimpleNamespace(
            **self.page_fact_reference
        )

        self.activity_fact_record = SimpleNamespace(
            **self.activity_fact_reference
        )

        self.version_source_record = SimpleNamespace(
            **self.version_source_reference
        )

        self.page_source_record = SimpleNamespace(
            **self.page_source_reference
        )

        self.db.get.side_effect = [
            self.version_record,
            self.storybook_record,
        ]

        self.configure_detail_results()

    def configure_detail_results(
        self,
        pages=None,
        activities=None,
        fact_rows=None,
        source_rows=None,
    ):

        if pages is None:

            pages = [
                self.page_record
            ]

        if activities is None:

            activities = [
                self.activity_record
            ]

        if fact_rows is None:

            fact_rows = [
                (
                    self.page_fact_record,
                    self.fact_record,
                ),
                (
                    self.activity_fact_record,
                    self.fact_record,
                ),
            ]

        if source_rows is None:

            source_rows = [
                self.version_source_record,
                self.page_source_record,
            ]

        results = [
            records_result(pages),
            records_result(activities),
        ]

        # The service skips its fact query
        # when no pages or activities exist.

        if pages or activities:

            results.append(
                rows_result(fact_rows)
            )

        results.append(
            records_result(source_rows)
        )

        self.db.execute.side_effect = results

    def retrieve(self):

        return get_storybook_version_detail(
            db=self.db,
            story_version_id=self.version_id,
        )

    def test_complete_storybook_detail(self):

        result = self.retrieve()

        self.assertEqual(
            result["id"],
            self.version_id,
        )

        self.assertEqual(
            result["storybook"]["id"],
            self.storybook_id,
        )

        self.assertEqual(
            len(result["pages"]),
            1,
        )

        self.assertEqual(
            len(result["activities"]),
            1,
        )

    def test_page_fact_evidence_included(self):

        result = self.retrieve()

        reference = (
            result["pages"][0]
            ["fact_references"][0]
        )

        self.assertEqual(
            reference["knowledge_fact_id"],
            self.fact_id,
        )

        self.assertEqual(
            reference["fact"]["fact_text"],
            self.fact["fact_text"],
        )

        self.assertEqual(
            reference["fact"]["evidence_excerpt"],
            self.fact["evidence_excerpt"],
        )

    def test_activity_fact_reference_included(self):

        result = self.retrieve()

        activity = result["activities"][0]

        self.assertEqual(
            activity["id"],
            self.activity_id,
        )

        self.assertEqual(
            activity["fact_references"][0]
            ["knowledge_fact_id"],
            self.fact_id,
        )

        self.assertEqual(
            activity["content"]
            ["correct_option_index"],
            0,
        )

    def test_version_source_snapshot_included(self):

        result = self.retrieve()

        sources = result["source_references"]

        self.assertEqual(
            len(sources),
            1,
        )

        self.assertEqual(
            sources[0]["knowledge_source_id"],
            self.source_id,
        )

        self.assertEqual(
            sources[0]["publisher_snapshot"],
            "Simulated Publisher",
        )

    def test_page_source_snapshot_included(self):

        result = self.retrieve()

        sources = (
            result["pages"][0]
            ["source_references"]
        )

        self.assertEqual(
            len(sources),
            1,
        )

        self.assertEqual(
            sources[0]["story_page_id"],
            self.page_id,
        )

        self.assertTrue(
            sources[0][
                "attribution_required_snapshot"
            ]
        )

    def test_page_and_version_sources_are_separate(
        self,
    ):

        result = self.retrieve()

        version_reference = (
            result["source_references"][0]
        )

        page_reference = (
            result["pages"][0]
            ["source_references"][0]
        )

        self.assertIsNone(
            version_reference[
                "story_page_id"
            ]
        )

        self.assertIsNone(
            page_reference[
                "story_version_id"
            ]
        )

    def test_nullable_media_metadata(self):

        result = self.retrieve()

        page = result["pages"][0]

        self.assertIsNone(
            page["illustration_url"]
        )

        self.assertIsNone(
            page["narration_url"]
        )

    def test_missing_knowledge_fact_reference(self):

        self.configure_detail_results(
            fact_rows=[
                (
                    self.page_fact_record,
                    None,
                ),
            ],
        )

        with self.assertRaises(
            StorybookQueryError
        ):

            self.retrieve()

        self.db.commit.assert_not_called()

    def test_empty_storybook_content(self):

        self.configure_detail_results(
            pages=[],
            activities=[],
            fact_rows=[],
            source_rows=[],
        )

        result = self.retrieve()

        self.assertEqual(
            result["pages"],
            [],
        )

        self.assertEqual(
            result["activities"],
            [],
        )

        self.assertEqual(
            result["source_references"],
            [],
        )

        self.assertEqual(
            self.db.execute.call_count,
            3,
        )

    def test_page_order_query(self):

        self.retrieve()

        statement = (
            self.db.execute.call_args_list[0]
            .args[0]
        )

        sql = str(statement)

        self.assertIn(
            "ORDER BY story_pages.page_number",
            sql,
        )

    def test_activity_order_query(self):

        self.retrieve()

        statement = (
            self.db.execute.call_args_list[1]
            .args[0]
        )

        sql = str(statement)

        self.assertIn(
            "ORDER BY story_activities.sequence",
            sql,
        )

    def test_multiple_pages_preserve_order(self):

        second_page = SimpleNamespace(
            **{
                **self.page,
                "id": uuid.uuid4(),
                "page_number": 2,
                "page_text": (
                    "Our adventure continues."
                ),
            }
        )

        self.configure_detail_results(
            pages=[
                self.page_record,
                second_page,
            ],
        )

        result = self.retrieve()

        self.assertEqual(
            [
                page["page_number"]
                for page in result["pages"]
            ],
            [1, 2],
        )

    def test_bulk_query_count(self):

        self.retrieve()

        self.assertEqual(
            self.db.get.call_count,
            2,
        )

        self.assertEqual(
            self.db.execute.call_count,
            4,
        )

    def test_more_pages_do_not_increase_query_count(
        self,
    ):

        pages = [
            self.page_record
        ]

        for number in range(2, 7):

            pages.append(
                SimpleNamespace(
                    **{
                        **self.page,
                        "id": uuid.uuid4(),
                        "page_number": number,
                    }
                )
            )

        self.configure_detail_results(
            pages=pages,
        )

        result = self.retrieve()

        self.assertEqual(
            len(result["pages"]),
            6,
        )

        self.assertEqual(
            self.db.get.call_count,
            2,
        )

        self.assertEqual(
            self.db.execute.call_count,
            4,
        )

    def test_detail_read_only(self):

        self.retrieve()

        self.db.commit.assert_not_called()

        self.db.rollback.assert_not_called()

        self.db.add.assert_not_called()

        self.db.delete.assert_not_called()

        self.db.flush.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)