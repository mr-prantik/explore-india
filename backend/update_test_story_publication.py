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


MIGRATION_FILE = (
    Path(__file__).resolve().parent
    / "migrations"
    / "versions"
    / "a6c4f17a87a4_add_story_version_publication_controls.py"
)


EXPECTED_REVISION = "a6c4f17a87a4"


def load_migration():

    if not MIGRATION_FILE.is_file():
        raise RuntimeError(
            "Publication migration file not found."
        )

    spec = importlib.util.spec_from_file_location(
        "story_publication_migration",
        MIGRATION_FILE,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "Could not load migration."
        )

    migration = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(migration)

    if migration.revision != EXPECTED_REVISION:
        raise RuntimeError(
            "Unexpected migration revision."
        )

    return migration


def get_schema_signature(connection):

    inspector = inspect(connection)

    return {
        "columns": {
            column["name"]: (
                str(column["type"]),
                column["nullable"],
            )
            for column in inspector.get_columns(
                "story_versions"
            )
        },

        "foreign_keys": {
            fk["name"]: (
                tuple(fk["constrained_columns"]),
                fk["referred_table"],
                tuple(fk["referred_columns"]),
                fk.get("options", {}).get("ondelete"),
            )
            for fk in inspector.get_foreign_keys(
                "story_versions"
            )
        },

        "check_constraints": {
            constraint["name"]: constraint["sqltext"]
            for constraint in
            inspector.get_check_constraints(
                "story_versions"
            )
        },

        "unique_constraints": {
            constraint["name"]: tuple(
                constraint["column_names"]
            )
            for constraint in
            inspector.get_unique_constraints(
                "story_versions"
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
                "story_versions"
            )
        },
    }


def main():

    database_name = verify_test_database()

    if database_name != "explore_india_test":
        raise RuntimeError(
            "Unsafe target database."
        )

    if engine.url.database == test_engine.url.database:
        raise RuntimeError(
            "Application and test databases are not isolated."
        )

    print("Application database:", engine.url.database)
    print("Target database:", database_name)

    # Read the application schema without modifying it.

    with engine.connect() as connection:

        application_schema = get_schema_signature(
            connection
        )

    if len(application_schema["columns"]) != 16:
        raise RuntimeError(
            "Application schema is not at the expected version."
        )

    migration = load_migration()

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":
            raise RuntimeError(
                "Unexpected target database."
            )

        before = get_schema_signature(connection)

        print(
            "Columns before synchronization:",
            len(before["columns"]),
        )

        if before == application_schema:

            print(
                "Test database is already synchronized."
            )

        elif set(before["columns"]) == {
            "id",
            "storybook_id",
            "age_band",
            "language_code",
            "version_number",
            "status",
            "created_at",
        }:

            print(
                "Applying publication controls migration..."
            )

            context = MigrationContext.configure(
                connection
            )

            # Run the verified migration using only
            # the isolated test database connection.

            with Operations.context(context):

                migration.upgrade()

        else:

            raise RuntimeError(
                "Unexpected or partially migrated test schema. "
                "Manual inspection required."
            )

        after = get_schema_signature(connection)

        print("\nSynchronization summary")

        print(
            "Total columns:",
            len(after["columns"]),
        )

        print(
            "Foreign keys:",
            len(after["foreign_keys"]),
        )

        print(
            "Check constraints:",
            len(after["check_constraints"]),
        )

        for component in application_schema:

            matches = (
                application_schema[component]
                == after[component]
            )

            print(
                component,
                "match:",
                matches,
            )

        schemas_match = (
            application_schema == after
        )

        print(
            "Complete schema match:",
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