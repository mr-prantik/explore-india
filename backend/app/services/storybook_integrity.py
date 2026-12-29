import hashlib
import hmac
import json

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)


FINGERPRINT_SCHEMA_VERSION = 1


class StorybookIntegrityError(ValueError):
    """Raised when storybook content integrity fails."""


def serialize_uuid(
    value: UUID | None,
) -> str | None:

    return (
        str(value)
        if value is not None
        else None
    )


def serialize_datetime(
    value: datetime | None,
) -> str | None:

    if value is None:

        return None

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):

        raise StorybookIntegrityError(
            "Fingerprint timestamps must "
            "include timezone information."
        )

    return value.astimezone(
        timezone.utc
    ).isoformat()


def canonical_json(
    payload: dict,
) -> str:
    """
    Generate a deterministic JSON representation.

    Dictionary key order is normalized, but
    meaningful list order is preserved.
    """

    try:

        return json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    except (TypeError, ValueError) as exc:

        raise StorybookIntegrityError(
            "Storybook content cannot be "
            "serialized for fingerprinting."
        ) from exc


def calculate_content_fingerprint(
    payload: dict,
) -> str:

    canonical_payload = canonical_json(
        payload
    )

    return hashlib.sha256(
        canonical_payload.encode("utf-8")
    ).hexdigest()


def build_storybook_content_payload(
    db: Session,
    story_version_id: UUID,
) -> dict:
    """
    Build a deterministic representation of the
    persisted storybook version and its dependencies.

    This function performs no database writes.

    Lifecycle operations must call it while holding
    the relevant storybook dependency locks.
    """

    version = db.get(
        StoryVersion,
        story_version_id,
        populate_existing=True,
    )

    if version is None:

        raise StorybookIntegrityError(
            "Storybook version not found."
        )

    storybook = db.get(
        Storybook,
        version.storybook_id,
        populate_existing=True,
    )

    if storybook is None:

        raise StorybookIntegrityError(
            "Parent storybook not found."
        )

    # --------------------------------------------------
    # 1. Load story pages
    # --------------------------------------------------

    pages = db.execute(
        select(StoryPage)
        .where(
            StoryPage.story_version_id
            == story_version_id
        )
        .order_by(
            StoryPage.page_number,
            StoryPage.id,
        )
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    page_ids = {
        page.id
        for page in pages
    }

    page_payload = []

    for page in pages:

        page_payload.append({
            "id": str(page.id),

            "page_number": page.page_number,

            "page_text": page.page_text,

            "illustration_prompt": (
                page.illustration_prompt
            ),

            "illustration_url": (
                page.illustration_url
            ),

            "alt_text": page.alt_text,

            "narration_url": (
                page.narration_url
            ),

            "narration_status": (
                page.narration_status
            ),
        })

    # --------------------------------------------------
    # 2. Load learning activities
    # --------------------------------------------------

    activities = db.execute(
        select(StoryActivity)
        .where(
            StoryActivity.story_version_id
            == story_version_id
        )
        .order_by(
            StoryActivity.sequence,
            StoryActivity.id,
        )
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    activity_ids = {
        activity.id
        for activity in activities
    }

    activity_payload = []

    for activity in activities:

        activity_payload.append({
            "id": str(activity.id),

            "page_id": serialize_uuid(
                activity.page_id
            ),

            "activity_type": (
                activity.activity_type
            ),

            "sequence": activity.sequence,

            "content": activity.content,
        })

    # --------------------------------------------------
    # 3. Load knowledge fact references
    # --------------------------------------------------

    fact_references = db.execute(
        select(StoryFact)
        .where(
            or_(
                StoryFact.story_page_id.in_(
                    page_ids
                ),

                StoryFact.story_activity_id.in_(
                    activity_ids
                ),
            )
        )
        .order_by(StoryFact.id)
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    fact_payload = []

    for reference in fact_references:

        fact_payload.append({
            "id": str(reference.id),

            "knowledge_fact_id": str(
                reference.knowledge_fact_id
            ),

            "story_page_id": serialize_uuid(
                reference.story_page_id
            ),

            "story_activity_id": serialize_uuid(
                reference.story_activity_id
            ),

            "fact_fingerprint": (
                reference.fact_fingerprint
            ),
        })

    # --------------------------------------------------
    # 4. Load source attribution snapshots
    # --------------------------------------------------

    source_references = db.execute(
        select(StorySource)
        .where(
            or_(
                StorySource.story_version_id
                == story_version_id,

                StorySource.story_page_id.in_(
                    page_ids
                ),
            )
        )
        .order_by(StorySource.id)
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    source_payload = []

    for reference in source_references:

        source_payload.append({
            "id": str(reference.id),

            "knowledge_source_id": str(
                reference.knowledge_source_id
            ),

            "story_version_id": serialize_uuid(
                reference.story_version_id
            ),

            "story_page_id": serialize_uuid(
                reference.story_page_id
            ),

            "publisher_snapshot": (
                reference.publisher_snapshot
            ),

            "source_title_snapshot": (
                reference.source_title_snapshot
            ),

            "source_url_snapshot": (
                reference.source_url_snapshot
            ),

            "license_name_snapshot": (
                reference.license_name_snapshot
            ),

            "attribution_required_snapshot": (
                reference.attribution_required_snapshot
            ),

            "attribution_text_snapshot": (
                reference.attribution_text_snapshot
            ),

            "permission_reviewed_at_snapshot": (
                serialize_datetime(
                    reference.permission_reviewed_at_snapshot
                )
            ),

            "permission_expires_at_snapshot": (
                serialize_datetime(
                    reference.permission_expires_at_snapshot
                )
            ),
        })

    # --------------------------------------------------
    # 5. Build the canonical content payload
    # --------------------------------------------------

    return {
        "fingerprint_schema_version": (
            FINGERPRINT_SCHEMA_VERSION
        ),

        "storybook_id": str(storybook.id),

        "story_version_id": str(version.id),

        "destination_id": str(
            storybook.destination_id
        ),

        "category_id": str(
            storybook.category_id
        ),

        "version_number": version.version_number,

        "age_band": version.age_band,

        "language_code": version.language_code,

        "title": version.title,

        "description": version.description,

        "generated_at": serialize_datetime(
            version.generated_at
        ),

        "pages": page_payload,

        "activities": activity_payload,

        "fact_references": fact_payload,

        "source_references": source_payload,
    }


def generate_storybook_content_fingerprint(
    db: Session,
    story_version_id: UUID,
) -> str:
    """
    Generate the SHA-256 fingerprint of the current
    persisted storybook version.
    """

    payload = build_storybook_content_payload(
        db=db,
        story_version_id=story_version_id,
    )

    return calculate_content_fingerprint(
        payload
    )


def validate_approved_content_fingerprint(
    db: Session,
    story_version_id: UUID,
) -> str:
    """
    Verify that currently persisted content matches
    the content approved by an administrator.
    """

    version = db.get(
        StoryVersion,
        story_version_id,
        populate_existing=True,
    )

    if version is None:

        raise StorybookIntegrityError(
            "Storybook version not found."
        )

    approved_fingerprint = (
        version.approved_content_fingerprint
    )

    if (
        not isinstance(
            approved_fingerprint,
            str,
        )
        or len(approved_fingerprint) != 64
        or any(
            character not in "0123456789abcdef"
            for character in approved_fingerprint
        )
    ):

        raise StorybookIntegrityError(
            "Storybook has no valid "
            "approved content fingerprint."
        )

    current_fingerprint = (
        generate_storybook_content_fingerprint(
            db=db,
            story_version_id=story_version_id,
        )
    )

    if not hmac.compare_digest(
        approved_fingerprint,
        current_fingerprint,
    ):

        raise StorybookIntegrityError(
            "Storybook content changed after approval. "
            "A new version and human review are required."
        )

    return current_fingerprint