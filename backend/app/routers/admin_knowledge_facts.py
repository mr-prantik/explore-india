
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin
from app.models import Parent

from app.schemas.knowledge_fact import (
    KnowledgeFactResponse,
    KnowledgeFactReviewRequest,
    KnowledgeFactListResponse,
    KnowledgeFactStatisticsResponse,
)

from app.services.fact_review import (
    FactNotFoundError,
    FactReviewError,
    list_knowledge_facts,
    get_knowledge_fact,
    review_knowledge_fact,
    get_knowledge_fact_statistics,
)


router = APIRouter(
    prefix="/api/admin/knowledge-facts",
    tags=["Admin - Knowledge Facts"],
)


@router.get(
    "/",
    response_model=KnowledgeFactListResponse,
)
def get_knowledge_facts(
    destination_id: UUID | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    knowledge_source_id: UUID | None = Query(default=None),
    review_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(pending|approved|rejected)$",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """List and filter educational knowledge facts."""

    try:

        return list_knowledge_facts(
            db=db,
            destination_id=destination_id,
            category_id=category_id,
            knowledge_source_id=knowledge_source_id,
            status=review_status,
            limit=limit,
            offset=offset,
        )

    except FactReviewError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


@router.get(
    "/statistics",
    response_model=KnowledgeFactStatisticsResponse,
)
def get_fact_statistics(
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """Return educational knowledge review statistics."""

    return get_knowledge_fact_statistics(
        db=db,
    )


@router.get(
    "/{fact_id}",
    response_model=KnowledgeFactResponse,
)
def get_fact(
    fact_id: UUID,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """Retrieve a fact and its supporting evidence."""

    try:

        return get_knowledge_fact(
            db=db,
            fact_id=fact_id,
        )

    except FactNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{fact_id}/review",
    response_model=KnowledgeFactResponse,
)
def review_fact(
    fact_id: UUID,
    request: KnowledgeFactReviewRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """Approve or reject an educational knowledge fact."""

    try:

        return review_knowledge_fact(
            db=db,
            fact_id=fact_id,
            decision=request.decision,
            review_notes=request.review_notes,
            reviewed_by=admin.id,
        )

    except FactNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except FactReviewError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
