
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

from app.services.source_permissions import (
    SourceOperation,
    SourcePermissionError,
    validate_source_permissions,
)


def validate_ingestion_permission(
    db: Session,
    knowledge_source_id: uuid.UUID,
    expected_url: str | None = None,
    operation: SourceOperation = SourceOperation.AI_PROCESSING,
) -> KnowledgeSource:
    """
    Load current source permissions and verify that
    the requested ingestion operation is permitted.

    This function does not approve sources or commit
    database changes.
    """

    source = db.get(
        KnowledgeSource,
        knowledge_source_id,
        populate_existing=True,
    )

    if source is None:

        raise SourcePermissionError(
            "Knowledge source was not found."
        )

    if (
        expected_url is not None
        and source.source_url != expected_url
    ):

        raise SourcePermissionError(
            "Source URL changed during ingestion."
        )

    if not validate_source_url(source.source_url):

        raise SourcePermissionError(
            "Source URL is not permitted."
        )

    validate_source_permissions(
        source,
        operation,
    )

    return source


def ingest_knowledge(
    db: Session,
    provider: AIProvider,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    knowledge_source_id: uuid.UUID,
) -> dict:
    """
    Retrieve, extract, validate and persist knowledge.

    Security and governance controls:

    - Mandatory administrator source approval.
    - Explicit automated retrieval permission.
    - Explicit AI processing permission.
    - Explicit evidence storage permission.
    - Valid licensing documentation.
    - Documented attribution requirements.
    - Permission expiration enforcement.
    - Current database permission checks.
    - Source URL consistency.
    - Permission revalidation before AI processing.
    - Permission revalidation after AI processing.
    - Mandatory human review of newly stored facts.

    Use a dedicated database session because this
    service manages transaction boundaries.
    """

    try:

        # -----------------------------------------
        # 1. Validate destination.
        # -----------------------------------------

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

        # -----------------------------------------
        # 2. Validate learning category.
        # -----------------------------------------

        category = db.get(
            LearningCategory,
            category_id,
        )

        if category is None:

            raise ValueError(
                "Learning category was not found."
            )

        # -----------------------------------------
        # 3. Initial permission checkpoint.
        #
        # Ingestion includes retrieval, AI processing
        # and evidence storage. All three operations
        # must be permitted before starting.
        # -----------------------------------------

        source = validate_ingestion_permission(
            db=db,
            knowledge_source_id=knowledge_source_id,
            operation=SourceOperation.FACT_STORAGE,
        )

        # Preserve context before ending the
        # initial read transaction.

        destination_name = destination.name
        category_name = category.name
        source_url = source.source_url

        db.rollback()

        # -----------------------------------------
        # 4. Retrieve approved source material.
        #
        # The retrieval service independently
        # validates automated retrieval permissions.
        # -----------------------------------------

        retrieval_results = retrieve_approved_sources(
            db,
            knowledge_source_id=knowledge_source_id,
        )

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

        # -----------------------------------------
        # 5. Pre-AI permission checkpoint.
        #
        # Permissions may have changed during
        # webpage retrieval.
        #
        # Never transmit source content to the
        # external AI provider without revalidation.
        # -----------------------------------------

        validate_ingestion_permission(
            db=db,
            knowledge_source_id=knowledge_source_id,
            expected_url=source_url,
            operation=SourceOperation.FACT_STORAGE,
        )

        # Do not keep a database transaction open
        # while waiting for an external AI response.

        db.rollback()

        # -----------------------------------------
        # 6. Extract and validate candidate facts.
        # -----------------------------------------

        extraction = extract_knowledge_facts(
            provider=provider,
            source_text=source_text,
            source_url=source_url,
            destination_name=destination_name,
            category_name=category_name,
        )

        # -----------------------------------------
        # 7. Post-AI permission checkpoint.
        #
        # Source permissions may have been revoked
        # or expired while the AI request was running.
        #
        # If permission validation fails, discard
        # generated results without storing facts.
        # -----------------------------------------

        validate_ingestion_permission(
            db=db,
            knowledge_source_id=knowledge_source_id,
            expected_url=source_url,
            operation=SourceOperation.FACT_STORAGE,
        )

        db.rollback()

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

        # -----------------------------------------
        # 8. Persist validated facts.
        #
        # The persistence service currently rechecks
        # source approval under a database row lock.
        #
        # Full storage permission enforcement will
        # also be integrated there in Step 29.17.
        # -----------------------------------------

        persistence = persist_knowledge_facts(
            db=db,
            knowledge_source_id=knowledge_source_id,
            destination_id=destination_id,
            category_id=category_id,
            source_url=source_url,
            source_text=source_text,
            facts=accepted_facts,
        )

        # -----------------------------------------
        # 9. Return ingestion summary.
        #
        # All newly stored facts remain pending
        # until an administrator reviews them.
        # -----------------------------------------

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
