from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import settings

from app.models import (
    Parent,
    Destination,
    LearningCategory,
    KnowledgeSource,
    KnowledgeFact,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)

from app.services.storybook_readiness import (
    validate_storybook_readiness,
)

from app.services.storybook_integrity import (
    generate_storybook_content_fingerprint,
    validate_approved_content_fingerprint,
)


class StorybookLifecycleError(ValueError):
    """Invalid storybook lifecycle operation."""


class StorybookVersionNotFoundError(
    StorybookLifecycleError
):
    """Requested storybook version does not exist."""


class StorybookAdministratorError(
    StorybookLifecycleError
):
    """Administrator authorization is required."""


VALID_TRANSITIONS = {
    "submit": ("draft", "pending_review"),
    "approve": ("pending_review", "approved"),
    "reject": ("pending_review", "rejected"),
    "publish": ("approved", "published"),
    "withdraw": ("published", "withdrawn"),
}


READINESS_OPERATIONS = {
    "submit",
    "approve",
    "publish",
}


def require_administrator(
    db: Session,
    administrator_id: UUID,
) -> Parent:
    """
    Verify administrator identity independently
    of the API authorization dependency.
    """

    administrator = db.execute(
        select(Parent)
        .where(
            Parent.id == administrator_id
        )
        .with_for_update(read=True)
        .execution_options(
            populate_existing=True
        )
    ).scalar_one_or_none()

    if (
        administrator is None
        or not administrator.is_verified
    ):

        raise StorybookAdministratorError(
            "Verified administrator account required."
        )

    admin_emails = {
        email.strip().lower()
        for email in settings.ADMIN_EMAILS.split(",")
        if email.strip()
    }

    if (
        administrator.email.strip().lower()
        not in admin_emails
    ):

        raise StorybookAdministratorError(
            "Administrator access required."
        )

    return administrator


def normalize_review_notes(
    value: str | None,
) -> str:

    if not isinstance(value, str):

        raise StorybookLifecycleError(
            "Review notes are required."
        )

    normalized = value.strip()

    if not 10 <= len(normalized) <= 5000:

        raise StorybookLifecycleError(
            "Review notes must contain between "
            "10 and 5000 characters."
        )

    return normalized


def normalize_withdrawal_reason(
    value: str | None,
) -> str:

    if not isinstance(value, str):

        raise StorybookLifecycleError(
            "Withdrawal reason is required."
        )

    normalized = value.strip()

    if not 10 <= len(normalized) <= 5000:

        raise StorybookLifecycleError(
            "Withdrawal reason must contain between "
            "10 and 5000 characters."
        )

    return normalized


def validate_status_transition(
    current_status: str,
    operation: str,
) -> str:

    if operation not in VALID_TRANSITIONS:

        raise StorybookLifecycleError(
            "Unsupported storybook lifecycle operation."
        )

    required_status, next_status = (
        VALID_TRANSITIONS[operation]
    )

    if current_status != required_status:

        raise StorybookLifecycleError(
            f"Cannot {operation} a storybook version "
            f"with status '{current_status}'."
        )

    return next_status


def lock_records(
    db: Session,
    model,
    record_ids,
    shared: bool = False,
):
    """
    Acquire deterministic database row locks.

    Sorting records by primary key helps maintain
    consistent lock acquisition order.
    """

    record_ids = set(record_ids)

    if not record_ids:
        return []

    records = db.execute(
        select(model)
        .where(model.id.in_(record_ids))
        .order_by(model.id)
        .with_for_update(read=shared)
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    if {record.id for record in records} != record_ids:

        raise StorybookLifecycleError(
            "A required storybook dependency "
            "was deleted or changed."
        )

    return records


def collect_storybook_dependencies(
    db: Session,
    version_id: UUID,
) -> dict:
    """
    Collect the complete dependency graph for a
    persisted storybook version.
    """

    page_ids = set(
        db.execute(
            select(StoryPage.id)
            .where(
                StoryPage.story_version_id == version_id
            )
        ).scalars().all()
    )

    activity_ids = set(
        db.execute(
            select(StoryActivity.id)
            .where(
                StoryActivity.story_version_id == version_id
            )
        ).scalars().all()
    )

    fact_references = db.execute(
        select(
            StoryFact.id,
            StoryFact.knowledge_fact_id,
        )
        .where(
            or_(
                StoryFact.story_page_id.in_(page_ids),
                StoryFact.story_activity_id.in_(
                    activity_ids
                ),
            )
        )
    ).all()

    fact_reference_ids = {
        reference_id
        for reference_id, _ in fact_references
    }

    fact_ids = {
        fact_id
        for _, fact_id in fact_references
    }

    source_references = db.execute(
        select(
            StorySource.id,
            StorySource.knowledge_source_id,
        )
        .where(
            or_(
                StorySource.story_version_id
                == version_id,

                StorySource.story_page_id.in_(
                    page_ids
                ),
            )
        )
    ).all()

    source_reference_ids = {
        reference_id
        for reference_id, _ in source_references
    }

    source_ids = {
        source_id
        for _, source_id in source_references
    }

    if fact_ids:

        fact_source_ids = db.execute(
            select(
                KnowledgeFact.knowledge_source_id
            )
            .where(
                KnowledgeFact.id.in_(fact_ids)
            )
        ).scalars().all()

        source_ids.update(fact_source_ids)

    return {
        "page_ids": page_ids,
        "activity_ids": activity_ids,
        "fact_reference_ids": fact_reference_ids,
        "source_reference_ids": source_reference_ids,
        "fact_ids": fact_ids,
        "source_ids": source_ids,
    }


def lock_storybook_version(
    db: Session,
    version_id: UUID,
    validate_dependencies: bool,
) -> tuple[Storybook, StoryVersion]:
    """
    Lock a storybook version and, when required,
    its supporting knowledge dependencies.

    Knowledge dependency locks follow the
    source-first strategy used by persistence.
    """

    context = db.execute(
        select(
            StoryVersion.storybook_id,
            Storybook.destination_id,
            Storybook.category_id,
        )
        .join(
            Storybook,
            StoryVersion.storybook_id
            == Storybook.id,
        )
        .where(
            StoryVersion.id == version_id
        )
    ).one_or_none()

    if context is None:

        raise StorybookVersionNotFoundError(
            "Storybook version not found."
        )

    storybook_id, destination_id, category_id = (
        context
    )

    dependencies = None

    if validate_dependencies:

        dependencies = collect_storybook_dependencies(
            db,
            version_id,
        )

        # 1. Lock registered knowledge sources.

        lock_records(
            db,
            KnowledgeSource,
            dependencies["source_ids"],
        )

        # 2. Lock referenced knowledge facts.

        lock_records(
            db,
            KnowledgeFact,
            dependencies["fact_ids"],
        )

        # 3. Lock the destination and category.

        lock_records(
            db,
            Destination,
            [destination_id],
            shared=True,
        )

        lock_records(
            db,
            LearningCategory,
            [category_id],
            shared=True,
        )

    # 4. Lock the parent storybook.
    # Serializes lifecycle operations for its versions.

    storybook = db.execute(
        select(Storybook)
        .where(
            Storybook.id == storybook_id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    ).scalar_one_or_none()

    if storybook is None:

        raise StorybookLifecycleError(
            "Storybook no longer exists."
        )

    if (
        storybook.destination_id != destination_id
        or storybook.category_id != category_id
    ):

        raise StorybookLifecycleError(
            "Storybook context changed during "
            "the lifecycle operation."
        )

    # 5. Lock the requested version.

    version = db.execute(
        select(StoryVersion)
        .where(
            StoryVersion.id == version_id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    ).scalar_one_or_none()

    if version is None:

        raise StorybookVersionNotFoundError(
            "Storybook version not found."
        )

    if version.storybook_id != storybook.id:

        raise StorybookLifecycleError(
            "Storybook version association changed."
        )

    if validate_dependencies:

        # 6. Lock persisted storybook content.

        lock_records(
            db,
            StoryPage,
            dependencies["page_ids"],
        )

        lock_records(
            db,
            StoryActivity,
            dependencies["activity_ids"],
        )

        lock_records(
            db,
            StoryFact,
            dependencies["fact_reference_ids"],
        )

        lock_records(
            db,
            StorySource,
            dependencies["source_reference_ids"],
        )

        # 7. Detect changed dependency relationships.

        current_dependencies = (
            collect_storybook_dependencies(
                db,
                version_id,
            )
        )

        if current_dependencies != dependencies:

            raise StorybookLifecycleError(
                "Storybook dependencies changed during "
                "the lifecycle operation. Please retry."
            )

    return storybook, version


def refresh_storybook_status(
    db: Session,
    storybook: Storybook,
) -> None:
    """
    Maintain the parent storybook status based on
    whether any of its versions remain published.
    """

    db.flush()

    published_version_id = db.execute(
        select(StoryVersion.id)
        .where(
            StoryVersion.storybook_id
            == storybook.id,

            StoryVersion.status == "published",
        )
        .limit(1)
    ).scalar_one_or_none()

    storybook.status = (
        "published"
        if published_version_id is not None
        else "draft"
    )


def withdraw_previous_published_version(
    db: Session,
    version: StoryVersion,
    administrator_id: UUID,
    now: datetime,
) -> UUID | None:
    """
    Withdraw an existing published version for
    the same storybook, age band and language.
    """

    previous_version = db.execute(
        select(StoryVersion)
        .where(
            StoryVersion.storybook_id
            == version.storybook_id,

            StoryVersion.age_band
            == version.age_band,

            StoryVersion.language_code
            == version.language_code,

            StoryVersion.status == "published",

            StoryVersion.id != version.id,
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    ).scalar_one_or_none()

    if previous_version is None:

        return None

    previous_version.status = "withdrawn"

    previous_version.withdrawn_by = administrator_id

    previous_version.withdrawn_at = now

    previous_version.withdrawal_reason = (
        f"Replaced by storybook version "
        f"{version.version_number}."
    )

    previous_version_id = previous_version.id

    # Flush the withdrawal before publishing
    # its replacement to satisfy the partial
    # unique publication index.

    db.flush()

    return previous_version_id


def perform_storybook_transition(
    db: Session,
    story_version_id: UUID,
    administrator_id: UUID,
    operation: str,
    review_notes: str | None = None,
    withdrawal_reason: str | None = None,
) -> dict:
    """
    Perform one authorized storybook lifecycle
    transition as a complete database transaction.

    Use a dedicated database session because
    this service owns its transaction boundaries.
    """

    try:

        if operation not in VALID_TRANSITIONS:

            raise StorybookLifecycleError(
                "Unsupported storybook lifecycle operation."
            )

        administrator = require_administrator(
            db,
            administrator_id,
        )

        administrator_id = administrator.id

        notes = None
        reason = None

        if operation in {"approve", "reject"}:

            notes = normalize_review_notes(
                review_notes
            )

        if operation == "withdraw":

            reason = normalize_withdrawal_reason(
                withdrawal_reason
            )

        requires_readiness = (
            operation in READINESS_OPERATIONS
        )

        storybook, version = lock_storybook_version(
            db=db,
            version_id=story_version_id,
            validate_dependencies=requires_readiness,
        )

        previous_status = version.status

        next_status = validate_status_transition(
            current_status=previous_status,
            operation=operation,
        )

        if requires_readiness:

            validate_storybook_readiness(
                db=db,
                story_version_id=version.id,
                require_illustrations=(
                    operation in {
                        "approve",
                        "publish",
                    }
                ),
            )

        now = datetime.now(timezone.utc)

        replaced_version_id = None

        # ------------------------------------------------
        # Submit for human review
        # ------------------------------------------------

        if operation == "submit":

            version.submitted_at = now

        # ------------------------------------------------
        # Approve or reject
        # ------------------------------------------------

        elif operation in {"approve", "reject"}:

            if operation == "approve":

                approved_fingerprint = (
                    generate_storybook_content_fingerprint(
                        db=db,
                        story_version_id=version.id,
                    )
                )

            else:

                approved_fingerprint = None

            version.reviewed_by = administrator_id

            version.reviewed_at = now

            version.review_notes = notes

            version.approved_content_fingerprint = (
                approved_fingerprint
            )

        # ------------------------------------------------
        # Publish an approved version
        # ------------------------------------------------

        elif operation == "publish":

            # Verify that the persisted storybook still
            # matches the administrator-approved content.

            validate_approved_content_fingerprint(
                db=db,
                story_version_id=version.id,
            )

            replaced_version_id = (
                withdraw_previous_published_version(
                    db=db,
                    version=version,
                    administrator_id=administrator_id,
                    now=now,
                )
            )

            version.published_by = administrator_id

            version.published_at = now
        # ------------------------------------------------
        # Withdraw published content
        # ------------------------------------------------

        elif operation == "withdraw":

            version.withdrawn_by = administrator_id

            version.withdrawn_at = now

            version.withdrawal_reason = reason

        version.status = next_status

        refresh_storybook_status(
            db,
            storybook,
        )

        result = {
            "storybook_id": str(storybook.id),

            "story_version_id": str(version.id),

            "version_number": version.version_number,

            "age_band": version.age_band,

            "language_code": version.language_code,

            "operation": operation,

            "previous_status": previous_status,

            "status": next_status,

            "storybook_status": storybook.status,

            "administrator_id": str(
                administrator_id
            ),

            "performed_at": now.isoformat(),

            "replaced_version_id": (
                str(replaced_version_id)
                if replaced_version_id is not None
                else None
            ),
        }

        db.commit()

        return result

    except Exception:

        db.rollback()

        raise


def submit_storybook_for_review(
    db: Session,
    story_version_id: UUID,
    administrator_id: UUID,
) -> dict:

    return perform_storybook_transition(
        db=db,
        story_version_id=story_version_id,
        administrator_id=administrator_id,
        operation="submit",
    )


def review_storybook_version(
    db: Session,
    story_version_id: UUID,
    administrator_id: UUID,
    decision: str,
    review_notes: str,
) -> dict:

    operations = {
        "approved": "approve",
        "rejected": "reject",
    }

    if decision not in operations:

        raise StorybookLifecycleError(
            "Decision must be approved or rejected."
        )

    return perform_storybook_transition(
        db=db,
        story_version_id=story_version_id,
        administrator_id=administrator_id,
        operation=operations[decision],
        review_notes=review_notes,
    )


def publish_storybook_version(
    db: Session,
    story_version_id: UUID,
    administrator_id: UUID,
) -> dict:

    return perform_storybook_transition(
        db=db,
        story_version_id=story_version_id,
        administrator_id=administrator_id,
        operation="publish",
    )


def withdraw_storybook_version(
    db: Session,
    story_version_id: UUID,
    administrator_id: UUID,
    withdrawal_reason: str,
) -> dict:

    return perform_storybook_transition(
        db=db,
        story_version_id=story_version_id,
        administrator_id=administrator_id,
        operation="withdraw",
        withdrawal_reason=withdrawal_reason,
    )