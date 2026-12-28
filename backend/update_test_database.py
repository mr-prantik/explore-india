
from sqlalchemy import inspect, text

from app.test_database import (
    test_engine,
    verify_test_database,
)


CONSTRAINT_NAME = "fk_knowledge_facts_reviewed_by"


def update_test_database():

    database_name = verify_test_database()

    if database_name != "explore_india_test":
        raise RuntimeError("Unsafe database target.")

    print("Target database:", database_name)

    with test_engine.begin() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "explore_india_test":
            raise RuntimeError("Unsafe database connection.")

        columns = {
            column["name"]
            for column in inspect(connection).get_columns(
                "knowledge_facts"
            )
        }

        if "reviewed_by" not in columns:

            connection.execute(
                text(
                    """
                    ALTER TABLE knowledge_facts
                    ADD COLUMN reviewed_by UUID
                    """
                )
            )

            print("Added reviewed_by column.")

        else:

            print("reviewed_by column already exists.")

        foreign_keys = inspect(
            connection
        ).get_foreign_keys("knowledge_facts")

        matching_keys = [
            key for key in foreign_keys
            if key["constrained_columns"] == ["reviewed_by"]
        ]

        if matching_keys:

            if len(matching_keys) != 1:
                raise RuntimeError(
                    "Unexpected reviewer constraints."
                )

            key = matching_keys[0]

            if (
                key["name"] != CONSTRAINT_NAME
                or key["referred_table"] != "parents"
                or key["referred_columns"] != ["id"]
                or key.get("options", {}).get("ondelete")
                != "SET NULL"
            ):
                raise RuntimeError(
                    "Unexpected reviewer constraint definition."
                )

            print("Reviewer foreign key already exists.")

        else:

            connection.execute(
                text(
                    """
                    ALTER TABLE knowledge_facts
                    ADD CONSTRAINT
                        fk_knowledge_facts_reviewed_by
                    FOREIGN KEY (reviewed_by)
                    REFERENCES parents(id)
                    ON DELETE SET NULL
                    """
                )
            )

            print("Added reviewer foreign-key constraint.")

    print("TEST DATABASE UPDATED SUCCESSFULLY")


if __name__ == "__main__":

    try:
        update_test_database()

    finally:
        test_engine.dispose()
