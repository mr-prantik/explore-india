from sqlalchemy import inspect, text

from app.test_database import (
    test_engine,
    verify_test_database,
)


def main():

    database_name = verify_test_database()

    if database_name != "explore_india_test":

        raise RuntimeError(
            "Refusing to modify a non-test database."
        )

    print("Target database:", database_name)

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":

            raise RuntimeError(
                "Unexpected database connection."
            )

        connection.execute(
            text(
                """
                ALTER TABLE story_versions
                ADD COLUMN IF NOT EXISTS
                approved_content_fingerprint VARCHAR(64)
                """
            )
        )

    columns = {
        column["name"]: column
        for column in inspect(
            test_engine
        ).get_columns("story_versions")
    }

    column = columns[
        "approved_content_fingerprint"
    ]

    print("Fingerprint column:", column["name"])

    print("Column type:", column["type"])

    print("Nullable:", column["nullable"])

    print(
        "TEST DATABASE SYNCHRONIZED SUCCESSFULLY"
    )


if __name__ == "__main__":

    main()