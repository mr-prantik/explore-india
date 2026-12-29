
from sqlalchemy import inspect, text

from app.test_database import (
    test_engine,
    verify_test_database,
)

from app.models.knowledge_source import KnowledgeSource


EXPECTED_DATABASE = "explore_india_test"


PERMISSION_COLUMNS = {
    "license_name": "VARCHAR(200)",
    "automated_retrieval_allowed": "BOOLEAN",
    "ai_processing_allowed": "BOOLEAN",
    "evidence_storage_allowed": "BOOLEAN",
    "educational_adaptation_allowed": "BOOLEAN",
    "commercial_use_allowed": "BOOLEAN",
    "attribution_required": "BOOLEAN",
    "attribution_text": "TEXT",
    "permission_reviewed_at": "TIMESTAMP WITH TIME ZONE",
    "permission_expires_at": "TIMESTAMP WITH TIME ZONE",
}


def update_test_source_permissions():

    database_name = verify_test_database()

    if database_name != EXPECTED_DATABASE:

        raise RuntimeError(
            "Unsafe database target. Migration aborted."
        )

    print("Target database:", database_name)

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != EXPECTED_DATABASE:

            raise RuntimeError(
                "Unexpected database connection."
            )

        existing_columns = {
            column["name"]
            for column in inspect(connection).get_columns(
                "knowledge_sources"
            )
        }

        print(
            "Columns before synchronization:",
            len(existing_columns),
        )

        added_count = 0
        skipped_count = 0

        for column_name, column_type in (
            PERMISSION_COLUMNS.items()
        ):

            if column_name in existing_columns:

                print(
                    "Already exists:",
                    column_name,
                )

                skipped_count += 1

                continue

            statement = text(
                f"ALTER TABLE knowledge_sources "
                f"ADD COLUMN {column_name} "
                f"{column_type} NULL"
            )

            connection.execute(statement)

            added_count += 1

            print("Added:", column_name)

        actual_columns = {
            column["name"]: column
            for column in inspect(connection).get_columns(
                "knowledge_sources"
            )
        }

        expected_columns = {
            column.name
            for column in KnowledgeSource.__table__.columns
        }

        if set(actual_columns) != expected_columns:

            missing = (
                expected_columns - set(actual_columns)
            )

            unexpected = (
                set(actual_columns) - expected_columns
            )

            raise RuntimeError(
                f"Schema mismatch. "
                f"Missing: {missing}. "
                f"Unexpected: {unexpected}."
            )

        for column_name in PERMISSION_COLUMNS:

            if not actual_columns[column_name]["nullable"]:

                raise RuntimeError(
                    f"Permission column must be nullable: "
                    f"{column_name}"
                )

        print("\nSynchronization summary")
        print("Columns added:", added_count)
        print("Columns skipped:", skipped_count)
        print("Total columns:", len(actual_columns))

    print(
        "\nTest database permission synchronization successful."
    )


if __name__ == "__main__":

    try:

        update_test_source_permissions()

    finally:

        test_engine.dispose()
