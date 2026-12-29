from sqlalchemy import inspect, text

from app.database import engine
from app.models import StoryFact
from app.test_database import (
    test_engine,
    verify_test_database,
)


def main():

    database_name = verify_test_database()

    if database_name != "explore_india_test":
        raise RuntimeError(
            "Unsafe target database."
        )

    if test_engine.url.database == engine.url.database:
        raise RuntimeError(
            "Application and test databases must be isolated."
        )

    print("Application database:", engine.url.database)
    print("Target database:", database_name)

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":
            raise RuntimeError(
                "Unexpected database connection."
            )

        inspector = inspect(connection)

        if "story_facts" in inspector.get_table_names():

            print("Story facts table already exists.")

        else:

            StoryFact.__table__.create(
                bind=connection,
                checkfirst=True,
            )

            print("Created story_facts table.")

        inspector = inspect(connection)

        print(
            "Total columns:",
            len(inspector.get_columns("story_facts")),
        )

        print(
            "Foreign keys:",
            len(inspector.get_foreign_keys("story_facts")),
        )

        print(
            "Unique constraints:",
            len(inspector.get_unique_constraints("story_facts")),
        )

        print(
            "Check constraints:",
            len(inspector.get_check_constraints("story_facts")),
        )

    print("TEST DATABASE SYNCHRONIZED SUCCESSFULLY")


if __name__ == "__main__":
    main()