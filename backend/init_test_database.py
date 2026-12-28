
from sqlalchemy import inspect, text

from app.database import Base
from app.database import engine as application_engine

from app.test_database import (
    test_engine,
    TEST_DATABASE_NAME,
    verify_test_database,
)

# Register all application database models.

import app.models


def initialize_test_database():

    print("=" * 60)
    print("EXPLORE INDIA - TEST DATABASE INITIALIZATION")
    print("=" * 60)

    database_name = verify_test_database()

    if database_name != TEST_DATABASE_NAME:
        raise RuntimeError(
            "Unexpected database target."
        )

    if database_name == application_engine.url.database:
        raise RuntimeError(
            "Refusing to initialize application database."
        )

    registered_tables = sorted(
        Base.metadata.tables.keys()
    )

    required_tables = {
        "parents",
        "child_profiles",
        "email_verification_tokens",
        "passport_stamps",
        "quiz_attempts",
        "destinations",
        "learning_categories",
        "knowledge_sources",
        "knowledge_facts",
        "storybooks",
        "story_versions",
        "story_pages",
        "story_activities",
        "story_sources",
    }

    missing_tables = (
        required_tables - set(registered_tables)
    )

    if missing_tables:
        raise RuntimeError(
            f"Missing registered models: "
            f"{sorted(missing_tables)}"
        )

    print("Application database:",
          application_engine.url.database)

    print("Target database:", database_name)

    print("Registered tables:", len(registered_tables))

    print("\nCreating test database schema...")

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != TEST_DATABASE_NAME:
            raise RuntimeError(
                "Unsafe database target."
            )

        Base.metadata.create_all(bind=connection)

    tables = sorted(
        inspect(test_engine).get_table_names()
    )

    print("\nCREATED TABLES")
    print("-" * 60)

    for table in tables:
        print(table)

    print("-" * 60)
    print("Total tables:", len(tables))
    print("TEST DATABASE INITIALIZED SUCCESSFULLY")
    print("=" * 60)


if __name__ == "__main__":

    try:
        initialize_test_database()

    finally:
        test_engine.dispose()
