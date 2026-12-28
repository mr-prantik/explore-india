
import uuid

from sqlalchemy.orm import Session

from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource

from app.services.ai.base import AIProvider

from app.services.knowledge_retrieval import (
    retrieve_approved_sources,
    validate_source_url,
)

from app.services.ai_fact_extraction import (
    extract_knowledge_facts,
)

from app.services.knowledge_persistence import (
    persist_knowledge_facts,
)


def ingest_knowledge(
    db: Session,
    provider: AIProvider,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    knowledge_source_id: uuid.UUID,
) -> dict:
    """
    Retrieve, extract, validate and persist knowledge.

    Only approved sources may be processed.

    All newly stored facts require human review.

    Use a dedicated database session because this
    service manages transaction boundaries.
    """

    try:

        # 1. Validate destination.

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

        # 2. Validate learning category.

        category = db.get(
            LearningCategory,
            category_id,
        )

        if category is None:
            raise ValueError(
                "Learning category was not found."
            )

        # 3. Validate knowledge source.

        source = db.get(
            KnowledgeSource,
            knowledge_source_id,
        )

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

        if not all([
            source.license_info,
            source.policy_url,
            source.review_notes,
            source.reviewed_at,
            source.robots_checked_at,
        ]):
            raise ValueError(
                "Source approval information is incomplete."
            )

        if not validate_source_url(source.source_url):
            raise ValueError(
                "Source URL is not permitted."
            )

        # Preserve context before ending the read
        # transaction.

        destination_name = destination.name
        category_name = category.name
        source_url = source.source_url

        db.rollback()

        # 4. Retrieve approved source material.

        retrieval_results = retrieve_approved_sources(
            db,
            knowledge_source_id=knowledge_source_id,
        )

        # End the retrieval read transaction before
        # making an external AI request.

        db.rollback()

        selected_page = None

        for result in retrieval_results:

            if result.get("status") != "retrieved":
                continue

            page = result.get("page")

            if not isinstance(page, dict):
                continue

            if page.get("source_url") == source_url:
                selected_page = page
                break

        if selected_page is None:
            return {
                "status": "retrieval_unavailable",
                "destination": destination_name,
                "category": category_name,
                "source_url": source_url,
                "inserted_count": 0,
            }

        source_text = selected_page.get(
            "extracted_text"
        )

        if (
            not isinstance(source_text, str)
            or not source_text.strip()
        ):
            return {
                "status": "no_readable_content",
                "destination": destination_name,
                "category": category_name,
                "source_url": source_url,
                "inserted_count": 0,
            }

        # 5. Recheck source approval before AI processing.

        source = db.get(
            KnowledgeSource,
            knowledge_source_id,
        )

        if (
            source is None
            or source.verification_status != "approved"
            or source.source_url != source_url
            or source.robots_allowed is not True
            or not all([
                source.license_info,
                source.policy_url,
                source.review_notes,
                source.reviewed_at,
                source.robots_checked_at,
            ])
        ):
            raise ValueError(
                "Source approval changed during retrieval."
            )

        db.rollback()

        # 6. Extract and validate candidate facts.

        extraction = extract_knowledge_facts(
            provider=provider,
            source_text=source_text,
            source_url=source_url,
            destination_name=destination_name,
            category_name=category_name,
        )

        accepted_facts = extraction["accepted"]

        if not accepted_facts:
            return {
                "status": "no_valid_facts",
                "destination": destination_name,
                "category": category_name,
                "source_url": source_url,
                "total_candidates": extraction[
                    "total_candidates"
                ],
                "rejected_count": extraction[
                    "rejected_count"
                ],
                "inserted_count": 0,
            }

        # 7. Persist validated facts.
        # Persistence rechecks approval under a row lock.

        persistence = persist_knowledge_facts(
            db=db,
            knowledge_source_id=knowledge_source_id,
            destination_id=destination_id,
            category_id=category_id,
            source_url=source_url,
            source_text=source_text,
            facts=accepted_facts,
        )

        return {
            **persistence,
            "status": "completed",
            "ai_total_candidates": extraction[
                "total_candidates"
            ],
            "ai_accepted_count": extraction[
                "accepted_count"
            ],
            "ai_rejected_count": extraction[
                "rejected_count"
            ],
            "review_status": "pending",
        }

    except Exception:

        db.rollback()

        raise
