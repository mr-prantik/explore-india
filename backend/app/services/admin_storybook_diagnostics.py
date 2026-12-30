import hmac

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.admin_storybook import (
    StorybookReadinessResponse,
    StorybookIntegrityResponse,
)

from app.services.storybook_query import (
    get_storybook_version,
)

from app.services.storybook_readiness import (
    StorybookReadinessError,
    validate_storybook_readiness,
)

from app.services.storybook_validation import (
    StorybookValidationError,
)

from app.services.storybook_integrity import (
    StorybookIntegrityError,
    generate_storybook_content_fingerprint,
)


# ======================================================
# DIAGNOSTIC HELPERS
# ======================================================


def normalize_validation_issues(
    issues,
) -> list[str]:
    """
    Convert validation issues into administrator
    readable diagnostic messages.
    """

    normalized = []

    for issue in issues:

        message = getattr(
            issue,
            "message",
            issue,
        )

        message = str(message).strip()

        if message:

            normalized.append(
                message
            )

    return normalized


def is_valid_fingerprint_format(
    fingerprint: str | None,
) -> bool:
    """
    Verify the expected lowercase SHA-256 format.
    """

    return (
        isinstance(fingerprint, str)

        and len(fingerprint) == 64

        and all(
            character in "0123456789abcdef"
            for character in fingerprint
        )
    )


# ======================================================
# STORYBOOK READINESS REPORT
# ======================================================


def get_storybook_readiness_report(
    db: Session,
    story_version_id: UUID,
    require_illustrations: bool = False,
) -> dict:
    """
    Generate a structured administrator readiness report.

    This service converts expected validation failures
    into diagnostic responses instead of treating
    them as unexpected server errors.

    A missing storybook version remains a not-found error.

    This is a read-only operation. It does not approve,
    publish or modify storybook content.
    """

    # --------------------------------------------------
    # 1. Load the requested version
    # --------------------------------------------------

    version = get_storybook_version(
        db=db,

        story_version_id=story_version_id,
    )

    base_response = {
        "storybook_id": version.storybook_id,

        "story_version_id": version.id,

        "age_band": version.age_band,

        "language_code": version.language_code,

        "require_illustrations": (
            require_illustrations
        ),

        "requires_human_review": True,
    }

    # --------------------------------------------------
    # 2. Validate storybook readiness
    # --------------------------------------------------

    try:

        readiness = validate_storybook_readiness(
            db=db,

            story_version_id=story_version_id,

            require_illustrations=(
                require_illustrations
            ),
        )

        report = readiness.validation_report

        response = StorybookReadinessResponse(
            **base_response,

            is_ready=report.is_valid,

            issues=normalize_validation_issues(
                report.issues
            ),

            page_count=report.page_count,

            activity_count=report.activity_count,

            page_word_counts=list(
                report.page_word_counts
            ),

            distinct_fact_count=(
                report.distinct_fact_count
            ),

            fact_ids=list(
                readiness.fact_ids
            ),

            source_ids=list(
                readiness.source_ids
            ),

            checked_at=readiness.checked_at,
        )

        return response.model_dump()

    # --------------------------------------------------
    # 3. Structured candidate validation failure
    # --------------------------------------------------

    except StorybookValidationError as exc:

        report = exc.report

        issues = normalize_validation_issues(
            report.issues
        )

        if not issues:

            issues = [
                "Storybook content failed validation."
            ]

        response = StorybookReadinessResponse(
            **base_response,

            is_ready=False,

            issues=issues,

            page_count=report.page_count,

            activity_count=report.activity_count,

            page_word_counts=list(
                report.page_word_counts
            ),

            distinct_fact_count=(
                report.distinct_fact_count
            ),

            checked_at=datetime.now(
                timezone.utc
            ),
        )

        return response.model_dump()

    # --------------------------------------------------
    # 4. Readiness or knowledge dependency failure
    # --------------------------------------------------

    except StorybookReadinessError as exc:

        response = StorybookReadinessResponse(
            **base_response,

            is_ready=False,

            issues=[
                str(exc)
            ],

            checked_at=datetime.now(
                timezone.utc
            ),
        )

        return response.model_dump()


# ======================================================
# STORYBOOK CONTENT INTEGRITY REPORT
# ======================================================


def get_storybook_integrity_report(
    db: Session,
    story_version_id: UUID,
) -> dict:
    """
    Compare the current content fingerprint with
    the administrator-approved fingerprint.

    Possible integrity statuses:

    - verified
    - missing_approval
    - mismatch
    - invalid_content

    This service performs no database writes and
    does not authorize publication.
    """

    # --------------------------------------------------
    # 1. Load the requested version
    # --------------------------------------------------

    version = get_storybook_version(
        db=db,

        story_version_id=story_version_id,
    )

    # --------------------------------------------------
    # 2. Calculate the current content fingerprint
    # --------------------------------------------------

    try:

        current_fingerprint = (
            generate_storybook_content_fingerprint(
                db=db,

                story_version_id=story_version_id,
            )
        )

    except StorybookIntegrityError as exc:

        response = StorybookIntegrityResponse(
            story_version_id=version.id,

            status=version.status,

            approved_content_fingerprint=(
                version.approved_content_fingerprint
            ),

            current_content_fingerprint=None,

            fingerprint_matches=False,

            integrity_status="invalid_content",

            checked_at=datetime.now(
                timezone.utc
            ),

            message=str(exc),
        )

        return response.model_dump()

    # Refreshing the version during fingerprint
    # generation may have updated its database state.

    approved_fingerprint = (
        version.approved_content_fingerprint
    )

    base_response = {
        "story_version_id": version.id,

        "status": version.status,

        "approved_content_fingerprint": (
            approved_fingerprint
        ),

        "current_content_fingerprint": (
            current_fingerprint
        ),

        "checked_at": datetime.now(
            timezone.utc
        ),
    }

    # --------------------------------------------------
    # 3. Missing administrator approval fingerprint
    # --------------------------------------------------

    if approved_fingerprint is None:

        response = StorybookIntegrityResponse(
            **base_response,

            fingerprint_matches=False,

            integrity_status="missing_approval",

            message=(
                "Storybook has no approved "
                "content fingerprint."
            ),
        )

        return response.model_dump()

    # --------------------------------------------------
    # 4. Invalid stored fingerprint format
    # --------------------------------------------------

    if not is_valid_fingerprint_format(
        approved_fingerprint
    ):

        response = StorybookIntegrityResponse(
            **base_response,

            fingerprint_matches=False,

            integrity_status="invalid_content",

            message=(
                "Stored approval fingerprint "
                "has an invalid format."
            ),
        )

        return response.model_dump()

    # --------------------------------------------------
    # 5. Compare the fingerprints
    # --------------------------------------------------

    fingerprint_matches = hmac.compare_digest(
        approved_fingerprint,

        current_fingerprint,
    )

    if not fingerprint_matches:

        response = StorybookIntegrityResponse(
            **base_response,

            fingerprint_matches=False,

            integrity_status="mismatch",

            message=(
                "Storybook content changed "
                "after administrator approval. "
                "A new version and human review "
                "are required before publication."
            ),
        )

        return response.model_dump()

    # --------------------------------------------------
    # 6. Successfully verified content integrity
    # --------------------------------------------------

    response = StorybookIntegrityResponse(
        **base_response,

        fingerprint_matches=True,

        integrity_status="verified",

        message=(
            "Current storybook content matches "
            "the approved content fingerprint."
        ),
    )

    return response.model_dump()