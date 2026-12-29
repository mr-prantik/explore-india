from app.database import SessionLocal

from app.models import (
    Destination,
    LearningCategory,
)

from app.services.storybook_knowledge import (
    InsufficientKnowledgeError,
    select_storybook_knowledge,
)


def main():

    with SessionLocal() as db:

        destination = db.query(Destination).filter_by(
            slug="rajasthan"
        ).one()

        category = db.query(LearningCategory).filter_by(
            slug="geography"
        ).one()

        print("Destination:", destination.name)
        print("Category:", category.name)
        print("Age band: 4-6")

        try:

            selection = select_storybook_knowledge(
                db=db,
                destination_id=destination.id,
                category_id=category.id,
                age_band="4-6",
                language_code="en",
            )

        except InsufficientKnowledgeError as exc:

            print("Selection blocked:", str(exc))
            print("Expected result: PASS")

        else:

            raise AssertionError(
                "Expected empty knowledge database, "
                f"but found {len(selection.facts)} "
                "eligible facts."
            )


if __name__ == "__main__":
    main()