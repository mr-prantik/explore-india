
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource
from app.models.knowledge_fact import KnowledgeFact

from app.services.knowledge_retrieval import (
    validate_source_url,
)

from app.services.knowledge_extraction import (
    ExtractedFact,
    normalize_text,
    process_fact_candidates,
)


def persist_knowledge_facts(
    db: Session,
    knowledge_source_id: uuid.UUID,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    source_url: str,
    source_text: str,
    facts: list[ExtractedFact],
) -> dict:
    """
    Store validated candidate facts as pending.

    This internal service must only receive source material
    from the trusted knowledge ingestion workflow.

    This function owns its database transaction.
    Use a dedicated database session.
    """

    try:

        # 1. Load and lock the knowledge source.

        source = db.execute(
            select(KnowledgeSource)
            .where(
                KnowledgeSource.id == knowledge_source_id
            )
            .with_for_update()
        ).scalar_one_or_none()

        if source is None:
            raise ValueError(
                "Knowledge source was not found."
            )

        if source.verification_status != "approved":
            raise ValueError(
                "Knowledge source is not approved."
            )

        if source.robots_allowed is not True:
            raise ValueError(
                "Source retrieval permission is missing."
            )

        if not source.license_info:
            raise ValueError(
                "Source licensing information is missing."
            )

        if not source.policy_url:
            raise ValueError(
                "Source policy URL is missing."
            )

        if not source.review_notes:
            raise ValueError(
                "Source review notes are missing."
            )

        if source.reviewed_at is None:
            raise ValueError(
                "Source review timestamp is missing."
            )

        if source.robots_checked_at is None:
            raise ValueError(
                "Source robots check is missing."
            )

        if source.source_url != source_url:
            raise ValueError(
                "Source URL does not match the registered source."
            )

        if not validate_source_url(source_url):
            raise ValueError(
                "Source URL is not permitted."
            )

        # 2. Verify the destination.

        destination = db.get(
            Destination,
            destination_id,
        )

        if destination is None:
            raise ValueError(
                "Destination was not found."
            )

        if not destination.is_active:
            raise ValueError(
                "Destination is inactive."
            )

        # 3. Verify the learning category.

        category = db.get(
            LearningCategory,
            category_id,
        )

        if category is None:
            raise ValueError(
                "Learning category was not found."
            )

        # 4. Revalidate candidate facts before persistence.

        if not isinstance(facts, list):
            raise ValueError(
                "Facts must be provided as a list."
            )

        candidates = []

        for fact in facts:

            if not isinstance(fact, ExtractedFact):
                raise ValueError(
                    "Invalid extracted fact object."
                )

            if fact.source_locator != source_url:
                raise ValueError(
                    "Fact source locator does not match."
                )

            candidates.append({
                "fact_text": fact.fact_text,
                "evidence_excerpt": fact.evidence_excerpt,
            })

        validation = process_fact_candidates(
            candidates=candidates,
            source_text=source_text,
            source_url=source_url,
        )

        if validation["rejected_count"] > 0:
            raise ValueError(
                "Candidate facts failed persistence validation."
            )

        # 5. Load existing facts for duplicate detection.

        existing_facts = db.execute(
            select(KnowledgeFact).where(
                KnowledgeFact.knowledge_source_id
                == knowledge_source_id,

                KnowledgeFact.destination_id
                == destination_id,

                KnowledgeFact.category_id
                == category_id,
            )
        ).scalars().all()

        existing_keys = {
            normalize_text(fact.fact_text).casefold()
            for fact in existing_facts
        }

        inserted_facts = []
        skipped_duplicates = 0

        # 6. Store new facts with pending review status.

        for fact in validation["accepted"]:

            fact_key = normalize_text(
                fact.fact_text
            ).casefold()

            if fact_key in existing_keys:

                skipped_duplicates += 1
                continue

            record = KnowledgeFact(
                id=uuid.uuid4(),

                destination_id=destination_id,

                category_id=category_id,

                knowledge_source_id=knowledge_source_id,

                fact_text=fact.fact_text,

                evidence_excerpt=fact.evidence_excerpt,

                source_locator=source_url,

                review_status="pending",

                reviewed_at=None,

                review_notes=None,
            )

            db.add(record)

            inserted_facts.append({
                "id": str(record.id),
                "fact_text": fact.fact_text,
                "review_status": "pending",
            })

            existing_keys.add(fact_key)

        result = {
            "knowledge_source_id": str(
                knowledge_source_id
            ),

            "destination_id": str(destination_id),

            "destination": destination.name,

            "category_id": str(category_id),

            "category": category.name,

            "total_candidates": len(facts),

            "inserted_count": len(inserted_facts),

            "skipped_duplicates": skipped_duplicates,

            "review_status": "pending",

            "inserted_facts": inserted_facts,
        }

        # 7. Commit the complete transaction.

        db.commit()

        return result

    except Exception:

        db.rollback()

        raise
