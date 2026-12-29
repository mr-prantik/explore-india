import importlib.util

from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations

from sqlalchemy import inspect, text

from app.database import engine

from app.test_database import (
    test_engine,
    verify_test_database,
)


EXPECTED_REVISION = "48225449e105"


MIGRATION_FILE = (
    Path(__file__).resolve().parent
    / "migrations"
    / "versions"
    / "48225449e105_add_storybook_persistence_metadata.py"
)


TARGET_TABLES = (
    "storybooks",
    "story_versions",
    "story_pages",
    "story_sources",
)


ADDED_COLUMNS = {

    "storybooks": set(),

    "story_versions": {
        "title",
        "description",
        "generated_at",
    },

    "story_pages": {
        "illustration_prompt",
    },

    "story_sources": {
        "publisher_snapshot",
        "source_title_snapshot",
        "source_url_snapshot",
        "license_name_snapshot",
        "attribution_required_snapshot",
        "attribution_text_snapshot",
        "permission_reviewed_at_snapshot",
        "permission_expires_at_snapshot",
    },
}


EXPECTED_COLUMN_COUNTS = {

    "storybooks": 8,

    "story_versions": 19,

    "story_pages": 9,

    "story_sources": 12,
}


NEW_UNIQUE_CONSTRAINT = (
    "uq_storybook_destination_category"
)


def load_migration():

    if not MIGRATION_FILE.is_file():

        raise RuntimeError(
            "Persistence metadata migration not found."
        )

    spec = importlib.util.spec_from_file_location(

        "storybook_persistence_migration",

        MIGRATION_FILE,
    )

    if spec is None or spec.loader is None:

        raise RuntimeError(
            "Could not load migration."
        )

    migration = importlib.util.module_from_spec(
        spec
    )

    spec.loader.exec_module(
        migration
    )

    if migration.revision != EXPECTED_REVISION:

        raise RuntimeError(
            "Unexpected migration revision."
        )

    return migration


def get_table_signature(
    connection,
    table_name,
):

    inspector = inspect(connection)

    return {

        "columns": {

            column["name"]: (
                str(column["type"]),
                column["nullable"],
            )

            for column in inspector.get_columns(
                table_name
            )
        },

        "foreign_keys": {

            fk["name"]: (

                tuple(fk["constrained_columns"]),

                fk["referred_table"],

                tuple(fk["referred_columns"]),

                fk.get(
                    "options",
                    {},
                ).get("ondelete"),
            )

            for fk in inspector.get_foreign_keys(
                table_name
            )
        },

        "check_constraints": {

            constraint["name"]: constraint["sqltext"]

            for constraint in
            inspector.get_check_constraints(
                table_name
            )
        },

        "unique_constraints": {

            constraint["name"]: tuple(
                constraint["column_names"]
            )

            for constraint in
            inspector.get_unique_constraints(
                table_name
            )
        },

        "indexes": {

            index["name"]: (

                tuple(index["column_names"]),

                index["unique"],

                index.get(
                    "dialect_options",
                    {},
                ).get("postgresql_where"),
            )

            for index in inspector.get_indexes(
                table_name
            )
        },
    }


def get_schema_signature(connection):

    return {

        table_name: get_table_signature(

            connection,

            table_name,
        )

        for table_name in TARGET_TABLES
    }


def validate_application_schema(schema):

    for table_name in TARGET_TABLES:

        actual = len(
            schema[table_name]["columns"]
        )

        expected = EXPECTED_COLUMN_COUNTS[
            table_name
        ]

        if actual != expected:

            raise RuntimeError(
                f"Unexpected application schema "
                f"for {table_name}."
            )

        actual_columns = set(
            schema[table_name]["columns"]
        )

        if not ADDED_COLUMNS[
            table_name
        ].issubset(actual_columns):

            raise RuntimeError(
                f"Missing persistence metadata "
                f"in {table_name}."
            )

    if (
        schema["storybooks"]["unique_constraints"].get(
            NEW_UNIQUE_CONSTRAINT
        )
        != ("destination_id", "category_id")
    ):

        raise RuntimeError(
            "Application storybook uniqueness "
            "constraint is missing or invalid."
        )


def is_previous_schema(
    test_schema,
    application_schema,
):

    for table_name in TARGET_TABLES:

        expected_previous_columns = {

            name: definition

            for name, definition in
            application_schema[
                table_name
            ]["columns"].items()

            if name not in ADDED_COLUMNS[
                table_name
            ]
        }

        if (
            test_schema[table_name]["columns"]
            != expected_previous_columns
        ):

            return False

    if (
        NEW_UNIQUE_CONSTRAINT
        in test_schema["storybooks"][
            "unique_constraints"
        ]
    ):

        return False

    return True


def main():

    database_name = verify_test_database()

    if database_name != "explore_india_test":

        raise RuntimeError(
            "Unsafe target database."
        )

    if engine.url.database == test_engine.url.database:

        raise RuntimeError(
            "Application and test databases "
            "must be isolated."
        )

    print("Application database:", engine.url.database)

    print("Target database:", database_name)

    # Read application schema without modifying it.

    with engine.connect() as connection:

        application_schema = get_schema_signature(
            connection
        )

    validate_application_schema(
        application_schema
    )

    migration = load_migration()

    # All test database schema changes occur
    # within one transaction.

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":

            raise RuntimeError(
                "Unexpected target database."
            )

        before = get_schema_signature(
            connection
        )

        print(
            "\nSchema before synchronization:"
        )

        for table_name in TARGET_TABLES:

            print(

                table_name,

                "| Columns:",

                len(before[table_name]["columns"]),
            )

        if before == application_schema:

            print(
                "\nTest database is already synchronized."
            )

        elif is_previous_schema(

            before,

            application_schema,
        ):

            # Verify that the uniqueness constraint
            # can be applied without data conflicts.

            duplicate_groups = connection.execute(

                text(
                    """
                    SELECT destination_id, category_id
                    FROM storybooks
                    GROUP BY destination_id, category_id
                    HAVING COUNT(*) > 1
                    """
                )

            ).all()

            if duplicate_groups:

                raise RuntimeError(
                    "Duplicate storybook groups exist. "
                    "Synchronization blocked."
                )

            print(
                "\nApplying persistence metadata migration..."
            )

            context = MigrationContext.configure(
                connection
            )

            with Operations.context(context):

                migration.upgrade()

        else:

            raise RuntimeError(
                "Unexpected or partially migrated test schema. "
                "Manual inspection required."
            )

        after = get_schema_signature(
            connection
        )

        print(
            "\nSchema after synchronization:"
        )

        for table_name in TARGET_TABLES:

            matches = (

                after[table_name]

                == application_schema[table_name]
            )

            print(

                table_name,

                "| Columns:",

                len(after[table_name]["columns"]),

                "| Matches:",

                matches,
            )

        schemas_match = (
            after == application_schema
        )

        print(
            "\nComplete schema match:",
            schemas_match,
        )

        if not schemas_match:

            raise RuntimeError(
                "Schema synchronization failed. "
                "Transaction will be rolled back."
            )

    print(
        "\nTEST DATABASE SYNCHRONIZED SUCCESSFULLY"
    )


if __name__ == "__main__":

    main()