
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import httpx

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import settings
from app.models.parent import Parent
from app.models.knowledge_source import KnowledgeSource

from app.services.knowledge_retrieval import (
    create_safe_client,
    check_robots_permission,
    validate_source_url,
)

from app.services.source_permissions import (
    SourceOperation,
    SourcePermissionError,
    validate_approval_permissions,
    validate_source_permissions,
    require_documentation,
)


VALID_STATUSES = {
    "pending",
    "approved",
    "rejected",
}


def list_knowledge_sources(
    db: Session,
    status: str | None = None,
) -> list[KnowledgeSource]:

    if status is not None and status not in VALID_STATUSES:

        raise ValueError(
            "Invalid source verification status."
        )

    query = db.query(KnowledgeSource)

    if status is not None:

        query = query.filter(
            KnowledgeSource.verification_status == status
        )

    return query.order_by(
        KnowledgeSource.publisher
    ).all()


def check_source_robots_permission(
    source_url: str,
) -> tuple[bool, str]:

    if not validate_source_url(source_url):

        return (
            False,
            "Source URL is not configured or invalid.",
        )

    try:

        with create_safe_client(source_url) as client:

            return check_robots_permission(
                client,
                source_url,
            )

    except httpx.TimeoutException:

        return (
            False,
            "Timed out while checking robots.txt.",
        )

    except httpx.HTTPError:

        return (
            False,
            "Could not verify robots.txt due to a network error.",
        )

    except (ValueError, OSError) as exc:

        return False, str(exc)


def validate_source_reviewer(
    db: Session,
    reviewed_by: UUID | None,
) -> Parent:

    if not isinstance(reviewed_by, UUID):

        raise SourcePermissionError(
            "A valid administrator reviewer is required."
        )

    reviewer = db.get(
        Parent,
        reviewed_by,
        populate_existing=True,
    )

    if reviewer is None:

        raise SourcePermissionError(
            "Administrator reviewer not found."
        )

    if reviewer.is_verified is not True:

        raise SourcePermissionError(
            "Administrator account is not verified."
        )

    allowed_admins = {
        email.strip().lower()
        for email in settings.ADMIN_EMAILS.split(",")
        if email.strip()
    }

    if reviewer.email.strip().lower() not in allowed_admins:

        raise SourcePermissionError(
            "Reviewer is not an authorized administrator."
        )

    return reviewer


def review_knowledge_source(
    db: Session,
    source_id: UUID,
    decision: str,
    license_info: str | None = None,
    policy_url: str | None = None,
    review_notes: str | None = None,
    reviewed_by: UUID | None = None,
    *,
    license_name: str | None = None,
    automated_retrieval_allowed: bool | None = None,
    ai_processing_allowed: bool | None = None,
    evidence_storage_allowed: bool | None = None,
    educational_adaptation_allowed: bool | None = None,
    commercial_use_allowed: bool | None = None,
    attribution_required: bool | None = None,
    attribution_text: str | None = None,
    permission_expires_at: datetime | None = None,
) -> KnowledgeSource:

    robots_failure_message = None

    try:

        if decision not in {"approved", "rejected"}:

            raise SourcePermissionError(
                "Decision must be approved or rejected."
            )

        reviewer = validate_source_reviewer(
            db,
            reviewed_by,
        )

        source = db.execute(
            select(KnowledgeSource)
            .where(
                KnowledgeSource.id == source_id
            )
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        ).scalar_one_or_none()

        if source is None:

            raise ValueError(
                "Knowledge source not found."
            )

        # ---------------------------------------------
        # Source rejection or approval revocation
        # ---------------------------------------------

        if decision == "rejected":

            if review_notes is None:

                normalized_notes = (
                    "Source rejected during "
                    "administrator review."
                )

            else:

                normalized_notes = require_documentation(
                    review_notes,
                    "Review notes",
                    5000,
                )

            source.verification_status = "rejected"
            source.review_notes = normalized_notes
            source.reviewed_by = reviewer.id
            source.reviewed_at = datetime.now(
                timezone.utc
            )

            db.commit()
            db.refresh(source)

            return source

        # ---------------------------------------------
        # Validate proposed approval declarations
        # ---------------------------------------------

        proposed_permissions = SimpleNamespace(
            license_name=license_name,
            license_info=license_info,
            policy_url=policy_url,

            automated_retrieval_allowed=(
                automated_retrieval_allowed
            ),

            ai_processing_allowed=(
                ai_processing_allowed
            ),

            evidence_storage_allowed=(
                evidence_storage_allowed
            ),

            educational_adaptation_allowed=(
                educational_adaptation_allowed
            ),

            commercial_use_allowed=(
                commercial_use_allowed
            ),

            attribution_required=attribution_required,
            attribution_text=attribution_text,

            permission_expires_at=(
                permission_expires_at
            ),

            review_notes=review_notes,
        )

        validate_approval_permissions(
            proposed_permissions
        )

        if not validate_source_url(
            source.source_url
        ):

            raise SourcePermissionError(
                "Source URL is not configured or invalid."
            )

        # ---------------------------------------------
        # Secure robots.txt verification
        # ---------------------------------------------

        robots_allowed, robots_message = (
            check_source_robots_permission(
                source.source_url
            )
        )

        now = datetime.now(timezone.utc)

        source.robots_checked_at = now
        source.robots_allowed = (
            robots_allowed is True
        )

        # ---------------------------------------------
        # Failed robots verification
        # ---------------------------------------------

        if robots_allowed is not True:

            source.verification_status = "pending"

            source.review_notes = (
                review_notes.strip()
                + "\nRobots check: "
                + robots_message
            )

            source.reviewed_by = reviewer.id
            source.reviewed_at = now

            robots_failure_message = (
                "Source was not approved: "
                + robots_message
            )

            # Persist the failed robots audit.
            # Do not grant the proposed permissions.

            db.commit()

        else:

            # Revalidate expiration after the network
            # request before saving any permissions.

            validate_approval_permissions(
                proposed_permissions,
                now=now,
            )

            # -----------------------------------------
            # Save licensing documentation
            # -----------------------------------------

            source.license_name = license_name.strip()
            source.license_info = license_info.strip()
            source.policy_url = policy_url.strip()

            # -----------------------------------------
            # Save explicit usage permissions
            # -----------------------------------------

            source.automated_retrieval_allowed = (
                automated_retrieval_allowed
            )

            source.ai_processing_allowed = (
                ai_processing_allowed
            )

            source.evidence_storage_allowed = (
                evidence_storage_allowed
            )

            source.educational_adaptation_allowed = (
                educational_adaptation_allowed
            )

            source.commercial_use_allowed = (
                commercial_use_allowed
            )

            # -----------------------------------------
            # Save attribution requirements
            # -----------------------------------------

            source.attribution_required = (
                attribution_required
            )

            source.attribution_text = (
                attribution_text.strip()
                if attribution_text is not None
                else None
            )

            # -----------------------------------------
            # Save permission lifecycle information
            # -----------------------------------------

            source.permission_reviewed_at = now

            source.permission_expires_at = (
                permission_expires_at
            )

            # -----------------------------------------
            # Save administrator audit information
            # -----------------------------------------

            source.review_notes = (
                review_notes.strip()
                + "\nRobots check: "
                + robots_message
            )

            source.reviewed_by = reviewer.id
            source.reviewed_at = now

            source.verification_status = "approved"

            # Final runtime validation before commit.

            validate_source_permissions(
                source,
                SourceOperation.APPROVAL,
                now=now,
            )

            db.commit()
            db.refresh(source)

            return source

    except Exception:

        db.rollback()

        raise

    # Raise outside the rollback handler because the
    # failed robots audit has intentionally been saved.

    if robots_failure_message is not None:

        raise SourcePermissionError(
            robots_failure_message
        )

    raise RuntimeError(
        "Unexpected source review outcome."
    )
