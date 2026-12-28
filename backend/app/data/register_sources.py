
from sqlalchemy import select

from app.database import SessionLocal
from app.models.knowledge_source import KnowledgeSource
from app.data.approved_sources import APPROVED_SOURCES


def register_sources():
    db = SessionLocal()

    created = 0
    existing = 0

    try:
        for source_data in APPROVED_SOURCES:
            source_url = source_data["source_url"]

            source = db.scalar(
                select(KnowledgeSource).where(
                    KnowledgeSource.source_url == source_url
                )
            )

            if source is None:
                source = KnowledgeSource(
                    publisher=source_data["publisher"],
                    source_title=source_data["source_title"],
                    source_url=source_url,
                    verification_status="pending",
                )

                db.add(source)
                created += 1
            else:
                existing += 1

        db.commit()

        print("\nKnowledge source registration complete!")
        print("---------------------------------------")
        print(f"New sources registered: {created}")
        print(f"Already registered: {existing}")
        print(f"Total configured sources: {len(APPROVED_SOURCES)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    register_sources()
