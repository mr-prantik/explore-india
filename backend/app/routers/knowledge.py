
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

from app.schemas.knowledge import (
    KnowledgeSourceResponse,
    KnowledgeSourceReviewRequest,
)

from app.services.source_review import (
    list_knowledge_sources,
    review_knowledge_source,
)


router = APIRouter(
    prefix="/api/admin/knowledge-sources",
    tags=["Admin - Knowledge Sources"],
)


@router.get(
    "/",
    response_model=list[KnowledgeSourceResponse],
)
def get_knowledge_sources(
    source_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(pending|approved|rejected)$",
    ),
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """List knowledge sources for administrator review."""

    return list_knowledge_sources(
        db=db,
        status=source_status,
    )


@router.patch(
    "/{source_id}/review",
    response_model=KnowledgeSourceResponse,
)
def review_source(
    source_id: UUID,
    request: KnowledgeSourceReviewRequest,
    db: Session = Depends(get_db),
    admin: Parent = Depends(get_current_admin),
):
    """
    Approve, reject or revoke a registered
    knowledge source using documented permissions.
    """

    try:

        return review_knowledge_source(
            db=db,
            source_id=source_id,

            decision=request.decision,

            # Licensing documentation

            license_name=request.license_name,
            license_info=request.license_info,
            policy_url=request.policy_url,

            # Explicit usage permissions

            automated_retrieval_allowed=(
                request.automated_retrieval_allowed
            ),

            ai_processing_allowed=(
                request.ai_processing_allowed
            ),

            evidence_storage_allowed=(
                request.evidence_storage_allowed
            ),

            educational_adaptation_allowed=(
                request.educational_adaptation_allowed
            ),

            commercial_use_allowed=(
                request.commercial_use_allowed
            ),

            # Attribution requirements

            attribution_required=(
                request.attribution_required
            ),

            attribution_text=(
                request.attribution_text
            ),

            # Permission lifecycle

            permission_expires_at=(
                request.permission_expires_at
            ),

            # Administrator audit

            review_notes=request.review_notes,
            reviewed_by=admin.id,
        )

    except ValueError as exc:

        message = str(exc)

        if message == "Knowledge source not found.":

            raise HTTPException(
                status_code=404,
                detail=message,
            ) from exc

        raise HTTPException(
            status_code=400,
            detail=message,
        ) from exc
