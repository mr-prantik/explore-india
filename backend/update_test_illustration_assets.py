from sqlalchemy import inspect

from app.database import engine

from app.test_database import (
    test_engine,
    verify_test_database,
)

from app.models import IllustrationAsset


EXPECTED_DATABASE = "explore_india_test"

TABLE_NAME = "illustration_assets"

EXPECTED_COLUMNS = 22

EXPECTED_FOREIGN_KEYS = 2

EXPECTED_CHECK_CONSTRAINTS = 9

EXPECTED_INDEXES = 5


def main():

    application_database = engine.url.database

    test_database = verify_test_database()

    print("=" * 65)
    print("EXPLORE INDIA - TEST ILLUSTRATION SCHEMA")
    print("=" * 65)

    print(
        "Application database:",
        application_database,
    )

    print(
        "Target database:",
        test_database,
    )

    if test_database != EXPECTED_DATABASE:

        raise RuntimeError(
            "Unexpected test database."
        )

    if test_engine.url.database != EXPECTED_DATABASE:

        raise RuntimeError(
            "Unsafe test engine database."
        )

    if (
        test_engine.url.get_backend_name()
        != "postgresql"
    ):

        raise RuntimeError(
            "PostgreSQL test database required."
        )

    if application_database == test_database:

        raise RuntimeError(
            "Application and test databases must differ."
        )

    inspector = inspect(test_engine)

    existing_tables = inspector.get_table_names()

    required_tables = {
        "parents",
        "story_pages",
    }

    missing_tables = (
        required_tables - set(existing_tables)
    )

    if missing_tables:

        raise RuntimeError(
            "Missing required tables: "
            + ", ".join(sorted(missing_tables))
        )

    if TABLE_NAME in existing_tables:

        print(
            "Illustration assets table already exists."
        )

    else:

        IllustrationAsset.__table__.create(
            bind=test_engine,
            checkfirst=True,
        )

        print(
            "Created illustration_assets table."
        )

    inspector = inspect(test_engine)

    columns = inspector.get_columns(
        TABLE_NAME
    )

    foreign_keys = inspector.get_foreign_keys(
        TABLE_NAME
    )

    check_constraints = (
        inspector.get_check_constraints(
            TABLE_NAME
        )
    )

    indexes = inspector.get_indexes(
        TABLE_NAME
    )

    print("\nSCHEMA VERIFICATION")
    print("-" * 65)

    print("Total columns:", len(columns))

    print(
        "Foreign keys:",
        len(foreign_keys),
    )

    print(
        "Check constraints:",
        len(check_constraints),
    )

    print("Indexes:", len(indexes))

    if len(columns) != EXPECTED_COLUMNS:

        raise RuntimeError(
            "Unexpected illustration asset column count."
        )

    if len(foreign_keys) != EXPECTED_FOREIGN_KEYS:

        raise RuntimeError(
            "Unexpected illustration asset foreign keys."
        )

    if (
        len(check_constraints)
        != EXPECTED_CHECK_CONSTRAINTS
    ):

        raise RuntimeError(
            "Unexpected illustration asset constraints."
        )

    if len(indexes) != EXPECTED_INDEXES:

        raise RuntimeError(
            "Unexpected illustration asset indexes."
        )

    attachment_index = next(
        (
            index
            for index in indexes
            if index["name"]
            == "uq_attached_illustration_per_page"
        ),
        None,
    )

    if (
        attachment_index is None
        or attachment_index["unique"] is not True
        or attachment_index["column_names"]
        != ["story_page_id"]
    ):

        raise RuntimeError(
            "Attachment uniqueness index is invalid."
        )

    predicate = attachment_index.get(
        "dialect_options",
        {},
    ).get("postgresql_where")

    if predicate is None:

        raise RuntimeError(
            "Partial attachment index is missing its predicate."
        )

    print(
        "Partial unique attachment index: Present"
    )

    print("=" * 65)

    print(
        "TEST DATABASE SCHEMA SYNCHRONIZED SUCCESSFULLY"
    )

    print("=" * 65)


if __name__ == "__main__":

    main()