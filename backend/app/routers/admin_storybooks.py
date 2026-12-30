import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)

from pydantic import ValidationError

from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import (
    get_current_admin,
)

from app.models import Parent

from app.schemas.admin_storybook import (
    AgeBand,
    StorybookStatus,
    StoryVersionStatus,
    StorybookGenerationRequest,
    StorybookReviewRequest,
    StorybookWithdrawalRequest,
    StorybookListResponse,
    StorybookVersionListResponse,
    StorybookVersionDetailResponse,
    StorybookGenerationResponse,
    StorybookReadinessResponse,
    StorybookIntegrityResponse,
    StorybookLifecycleResponse,
)

from app.services.ai.base import (
    AIProviderError,
)

from app.services.ai.provider import (
    get_storybook_provider,
)

from app.services.storybook_query import (
    StorybookQueryError,
    StorybookNotFoundError,
    StorybookVersionQueryNotFoundError,
    list_storybooks,
    list_storybook_versions,
    get_storybook_version_detail,
)

from app.services.storybook_lifecycle import (
    StorybookLifecycleError,
    StorybookAdministratorError,
    StorybookVersionNotFoundError,
    submit_storybook_for_review,
    review_storybook_version,
    publish_storybook_version,
    withdraw_storybook_version,
)

from app.services.storybook_generation import (
    StorybookKnowledgeChangedError,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.services.storybook_integrity import (
    StorybookIntegrityError,
)

from app.services.source_permissions import (
    SourcePermissionError,
)

from app.services.admin_storybook_generation import (
    generate_admin_storybook,
)

from app.services.admin_storybook_diagnostics import (
    get_storybook_readiness_report,
    get_storybook_integrity_report,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/admin/storybooks",

    tags=[
        "Admin - Storybooks"
    ],
)


# ======================================================
# CENTRALIZED SERVICE ERROR HANDLING
# ======================================================


def execute_storybook_operation(
    operation,
    **kwargs,
):
    """
    Translate expected domain errors into appropriate
    administrator API responses.

    Unexpected errors are not exposed directly
    to the API client.
    """

    try:

        return operation(
            **kwargs
        )

    except (
        StorybookNotFoundError,
        StorybookVersionQueryNotFoundError,
        StorybookVersionNotFoundError,
    ) as exc:

        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
            ),

            detail=str(exc),
        ) from exc

    except StorybookAdministratorError as exc:

        raise HTTPException(
            status_code=(
                status.HTTP_403_FORBIDDEN
            ),

            detail=str(exc),
        ) from exc

    except (
        StorybookKnowledgeChangedError,
        StorybookReadinessError,
        StorybookValidationError,
        StorybookIntegrityError,
        SourcePermissionError,
        StorybookLifecycleError,
    ) as exc:

        raise HTTPException(
            status_code=(
                status.HTTP_409_CONFLICT
            ),

            detail=str(exc),
        ) from exc

    except StorybookQueryError as exc:

        raise HTTPException(
            status_code=(
                status.HTTP_400_BAD_REQUEST
            ),

            detail=str(exc),
        ) from exc

    except AIProviderError as exc:

        logger.warning(
            "Storybook AI provider request failed."
        )

        raise HTTPException(
            status_code=(
                status.HTTP_502_BAD_GATEWAY
            ),

            detail=(
                "Storybook generation provider "
                "could not complete the request."
            ),
        ) from exc

    except ValidationError as exc:

        # Request-body validation is handled by FastAPI.
        # A validation failure here may indicate an
        # internal service or persisted-data problem.

        logger.exception(
            "Internal storybook schema validation failed."
        )

        raise HTTPException(
            status_code=(
                status.HTTP_500_INTERNAL_SERVER_ERROR
            ),

            detail=(
                "Storybook data could not be processed."
            ),
        ) from exc

    except ValueError as exc:

        logger.warning(
            "Storybook operation rejected "
            "due to invalid input or unavailable knowledge."
        )

        raise HTTPException(
            status_code=(
                status.HTTP_400_BAD_REQUEST
            ),

            detail=(
                "Storybook operation could not "
                "be completed with the supplied "
                "parameters or available knowledge."
            ),
        ) from exc

    except Exception as exc:

        logger.exception(
            "Unexpected administrator storybook error."
        )

        raise HTTPException(
            status_code=(
                status.HTTP_500_INTERNAL_SERVER_ERROR
            ),

            detail=(
                "An unexpected storybook error occurred."
            ),
        ) from exc


# ======================================================
# 1. LIST STORYBOOKS
# ======================================================


@router.get(
    "/",

    response_model=StorybookListResponse,
)
def get_admin_storybooks(
    destination_id: UUID | None = Query(
        default=None,
    ),

    category_id: UUID | None = Query(
        default=None,
    ),

    storybook_status: StorybookStatus | None = Query(
        default=None,

        alias="status",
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

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    List registered storybooks for administrator
    content management.
    """

    return execute_storybook_operation(
        list_storybooks,

        db=db,

        destination_id=destination_id,

        category_id=category_id,

        status=storybook_status,

        limit=limit,

        offset=offset,
    )


# ======================================================
# 2. GENERATE STORYBOOK DRAFT
# ======================================================


@router.post(
    "/generate",

    response_model=StorybookGenerationResponse,

    status_code=status.HTTP_201_CREATED,
)
def generate_storybook(
    request: StorybookGenerationRequest,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Generate and persist a new storybook draft using
    approved knowledge and the configured AI provider.

    Generated storybooks require human review.
    """

    administrator_id = admin.id

    # Create the provider only after successful
    # administrator authentication.

    try:

        provider = get_storybook_provider()

    except Exception as exc:

        logger.exception(
            "Unable to initialize "
            "the storybook AI provider."
        )

        raise HTTPException(
            status_code=(
                status.HTTP_503_SERVICE_UNAVAILABLE
            ),

            detail=(
                "Storybook generation provider "
                "is currently unavailable."
            ),
        ) from exc

    try:

        return execute_storybook_operation(
            generate_admin_storybook,

            db=db,

            provider=provider,

            administrator_id=(
                administrator_id
            ),

            destination_id=(
                request.destination_id
            ),

            category_id=request.category_id,

            age_band=request.age_band,

            language_code=request.language_code,
        )

    finally:

        # The router owns the provider it created.

        try:

            provider.close()

        except Exception:

            # Cleanup failures must not conceal an
            # already committed draft or replace
            # the original generation exception.

            logger.exception(
                "Unable to close "
                "the storybook AI provider."
            )


# ======================================================
# 3. LIST STORYBOOK VERSIONS
# ======================================================


@router.get(
    "/{storybook_id}/versions",

    response_model=StorybookVersionListResponse,
)
def get_admin_storybook_versions(
    storybook_id: UUID,

    age_band: AgeBand | None = Query(
        default=None,
    ),

    language_code: str | None = Query(
        default=None,

        min_length=1,

        max_length=10,
    ),

    version_status: StoryVersionStatus | None = Query(
        default=None,

        alias="status",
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

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Retrieve version history for a storybook.
    """

    return execute_storybook_operation(
        list_storybook_versions,

        db=db,

        storybook_id=storybook_id,

        age_band=age_band,

        language_code=language_code,

        status=version_status,

        limit=limit,

        offset=offset,
    )


# ======================================================
# 4. COMPLETE VERSION DETAILS
# ======================================================


@router.get(
    "/versions/{version_id}",

    response_model=StorybookVersionDetailResponse,
)
def get_admin_storybook_version(
    version_id: UUID,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Retrieve complete storybook content including
    pages, activities, supporting facts, evidence,
    source attribution and administrator audit fields.
    """

    return execute_storybook_operation(
        get_storybook_version_detail,

        db=db,

        story_version_id=version_id,
    )


# ======================================================
# 5. STORYBOOK READINESS
# ======================================================


@router.get(
    "/versions/{version_id}/readiness",

    response_model=StorybookReadinessResponse,
)
def get_admin_storybook_readiness(
    version_id: UUID,

    require_illustrations: bool = Query(
        default=False,
    ),

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Retrieve a read-only storybook readiness report.

    A failed readiness check is returned as a
    diagnostic response rather than a server error.
    """

    return execute_storybook_operation(
        get_storybook_readiness_report,

        db=db,

        story_version_id=version_id,

        require_illustrations=(
            require_illustrations
        ),
    )


# ======================================================
# 6. STORYBOOK INTEGRITY
# ======================================================


@router.get(
    "/versions/{version_id}/integrity",

    response_model=StorybookIntegrityResponse,
)
def get_admin_storybook_integrity(
    version_id: UUID,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Compare the currently persisted content with
    the administrator-approved fingerprint.
    """

    return execute_storybook_operation(
        get_storybook_integrity_report,

        db=db,

        story_version_id=version_id,
    )


# ======================================================
# 7. SUBMIT FOR HUMAN REVIEW
# ======================================================


@router.post(
    "/versions/{version_id}/submit",

    response_model=StorybookLifecycleResponse,
)
def submit_admin_storybook(
    version_id: UUID,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Submit a valid draft storybook for human review.
    """

    return execute_storybook_operation(
        submit_storybook_for_review,

        db=db,

        story_version_id=version_id,

        administrator_id=admin.id,
    )


# ======================================================
# 8. APPROVE OR REJECT
# ======================================================


@router.patch(
    "/versions/{version_id}/review",

    response_model=StorybookLifecycleResponse,
)
def review_admin_storybook(
    version_id: UUID,

    request: StorybookReviewRequest,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Approve or reject a storybook version following
    human educational and safety review.
    """

    return execute_storybook_operation(
        review_storybook_version,

        db=db,

        story_version_id=version_id,

        administrator_id=admin.id,

        decision=request.decision,

        review_notes=request.review_notes,
    )


# ======================================================
# 9. PUBLISH APPROVED CONTENT
# ======================================================


@router.post(
    "/versions/{version_id}/publish",

    response_model=StorybookLifecycleResponse,
)
def publish_admin_storybook(
    version_id: UUID,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Publish an approved storybook after verifying
    readiness and approved content integrity.
    """

    return execute_storybook_operation(
        publish_storybook_version,

        db=db,

        story_version_id=version_id,

        administrator_id=admin.id,
    )


# ======================================================
# 10. WITHDRAW PUBLISHED CONTENT
# ======================================================


@router.post(
    "/versions/{version_id}/withdraw",

    response_model=StorybookLifecycleResponse,
)
def withdraw_admin_storybook(
    version_id: UUID,

    request: StorybookWithdrawalRequest,

    db: Session = Depends(get_db),

    admin: Parent = Depends(
        get_current_admin
    ),
):
    """
    Withdraw published content while preserving
    historical storybook and administrator audit data.
    """

    return execute_storybook_operation(
        withdraw_storybook_version,

        db=db,

        story_version_id=version_id,

        administrator_id=admin.id,

        withdrawal_reason=(
            request.withdrawal_reason
        ),
    )