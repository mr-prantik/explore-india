
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import engine as application_engine


TEST_DATABASE_NAME = "explore_india_test"


test_database_url = application_engine.url.set(
    database=TEST_DATABASE_NAME
)


if test_database_url.database != TEST_DATABASE_NAME:
    raise RuntimeError(
        "Invalid test database configuration."
    )


if test_database_url.database == application_engine.url.database:
    raise RuntimeError(
        "Test database cannot be the application database."
    )


test_engine = create_engine(
    test_database_url,
    pool_pre_ping=True,
)


TestSessionLocal = sessionmaker(
    bind=test_engine,
    autocommit=False,
    autoflush=False,
)


def verify_test_database():

    with test_engine.connect() as connection:

        database_name = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != TEST_DATABASE_NAME:
            raise RuntimeError(
                "Connected to an unexpected database."
            )

        return database_name
