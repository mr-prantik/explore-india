from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    KnowledgeFact,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryActivity,
    StorySource,
    StoryFact,
)

from app.schemas.admin_storybook import (
    StorybookSummaryResponse,
    StorybookVersionSummaryResponse,
    StorybookVersionDetailResponse,
    StorybookKnowledgeFactResponse,
    StorybookFactReferenceResponse,
    StorybookSourceReferenceResponse,
    StorybookPageResponse,
    StorybookActivityResponse,
)


# ======================================================
# CUSTOM EXCEPTIONS
# ======================================================


class StorybookQueryError(ValueError):
    """Invalid storybook query."""


class StorybookNotFoundError(StorybookQueryError):
    """Requested storybook does not exist."""


class StorybookVersionQueryNotFoundError(
    StorybookQueryError
):
    """Requested storybook version does not exist."""


# ======================================================
# QUERY CONSTANTS
# ======================================================


VALID_STORYBOOK_STATUSES = {
    "draft",
    "published",
}


VALID_VERSION_STATUSES = {
    "draft",
    "pending_review",
    "approved",
    "rejected",
    "published",
    "withdrawn",
}


VALID_AGE_BANDS = {
    "4-6",
    "7-8",
    "9-10",
}


DEFAULT_PAGE_LIMIT = 50

MAX_PAGE_LIMIT = 100


# ======================================================
# PAGINATION VALIDATION
# ======================================================


def validate_pagination(
    limit: int,
    offset: int,
) -> None:

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_PAGE_LIMIT
    ):

        raise StorybookQueryError(
            "Limit must be between 1 and 100."
        )

    if (
        type(offset) is not int
        or offset < 0
    ):

        raise StorybookQueryError(
            "Offset must be a non-negative integer."
        )


# ======================================================
# STORYBOOK LISTING
# ======================================================


def list_storybooks(
    db: Session,
    destination_id: UUID | None = None,
    category_id: UUID | None = None,
    status: str | None = None,
    limit: int = DEFAULT_PAGE_LIMIT,
    offset: int = 0,
) -> dict:
    """
    Return a paginated administrator storybook catalog.

    Supports filtering by destination, category
    and parent storybook status.

    This function performs no database writes.
    """

    validate_pagination(
        limit,
        offset,
    )

    if (
        status is not None
        and status not in VALID_STORYBOOK_STATUSES
    ):

        raise StorybookQueryError(
            "Invalid storybook status."
        )

    filters = []

    if destination_id is not None:

        filters.append(
            Storybook.destination_id
            == destination_id
        )

    if category_id is not None:

        filters.append(
            Storybook.category_id
            == category_id
        )

    if status is not None:

        filters.append(
            Storybook.status == status
        )

    total = db.execute(
        select(
            func.count(Storybook.id)
        )
        .where(*filters)
    ).scalar_one()

    records = db.execute(
        select(Storybook)
        .where(*filters)
        .order_by(
            Storybook.created_at.desc(),
            Storybook.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    items = [
        StorybookSummaryResponse.model_validate(
            record
        ).model_dump()
        for record in records
    ]

    return {
        "items": items,

        "total": total,

        "limit": limit,

        "offset": offset,

        "has_more": (
            offset + len(items) < total
        ),
    }


# ======================================================
# INDIVIDUAL STORYBOOK
# ======================================================


def get_storybook(
    db: Session,
    storybook_id: UUID,
) -> Storybook:
    """
    Retrieve a parent storybook.
    """

    storybook = db.get(
        Storybook,
        storybook_id,
        populate_existing=True,
    )

    if storybook is None:

        raise StorybookNotFoundError(
            "Storybook not found."
        )

    return storybook


# ======================================================
# VERSION LISTING
# ======================================================


def list_storybook_versions(
    db: Session,
    storybook_id: UUID,
    age_band: str | None = None,
    language_code: str | None = None,
    status: str | None = None,
    limit: int = DEFAULT_PAGE_LIMIT,
    offset: int = 0,
) -> dict:
    """
    List versions belonging to a single storybook.

    Draft, approved, rejected, published and withdrawn
    versions remain visible to administrators.
    """

    validate_pagination(
        limit,
        offset,
    )

    if (
        age_band is not None
        and age_band not in VALID_AGE_BANDS
    ):

        raise StorybookQueryError(
            "Invalid storybook age band."
        )

    if language_code is not None:

        if not isinstance(
            language_code,
            str,
        ):

            raise StorybookQueryError(
                "Invalid language code."
            )

        language_code = language_code.strip()

        if (
            not language_code
            or len(language_code) > 10
        ):

            raise StorybookQueryError(
                "Invalid language code."
            )

    if (
        status is not None
        and status not in VALID_VERSION_STATUSES
    ):

        raise StorybookQueryError(
            "Invalid storybook version status."
        )

    # Distinguish a missing storybook from
    # a valid storybook without matching versions.

    get_storybook(
        db=db,
        storybook_id=storybook_id,
    )

    filters = [
        StoryVersion.storybook_id
        == storybook_id
    ]

    if age_band is not None:

        filters.append(
            StoryVersion.age_band
            == age_band
        )

    if language_code is not None:

        filters.append(
            StoryVersion.language_code
            == language_code
        )

    if status is not None:

        filters.append(
            StoryVersion.status
            == status
        )

    total = db.execute(
        select(
            func.count(StoryVersion.id)
        )
        .where(*filters)
    ).scalar_one()

    records = db.execute(
        select(StoryVersion)
        .where(*filters)
        .order_by(
            StoryVersion.created_at.desc(),
            StoryVersion.version_number.desc(),
            StoryVersion.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    items = [
        StorybookVersionSummaryResponse.model_validate(
            record
        ).model_dump()
        for record in records
    ]

    return {
        "items": items,

        "total": total,

        "limit": limit,

        "offset": offset,

        "has_more": (
            offset + len(items) < total
        ),
    }


# ======================================================
# INDIVIDUAL VERSION METADATA
# ======================================================


def get_storybook_version(
    db: Session,
    story_version_id: UUID,
) -> StoryVersion:
    """
    Retrieve version metadata.

    Administrator access includes versions that
    are not currently published.
    """

    version = db.get(
        StoryVersion,
        story_version_id,
        populate_existing=True,
    )

    if version is None:

        raise StorybookVersionQueryNotFoundError(
            "Storybook version not found."
        )

    return version


# ======================================================
# COMPLETE VERSION DETAILS
# ======================================================


def get_storybook_version_detail(
    db: Session,
    story_version_id: UUID,
) -> dict:
    """
    Retrieve the complete administrator view of
    a persisted storybook version.

    Includes:

    - Version metadata and lifecycle audit fields.
    - Parent storybook metadata.
    - Ordered storybook pages.
    - Learning activities.
    - Supporting knowledge facts and evidence.
    - Page-level and version-level source snapshots.

    Explicit bulk queries prevent repeated
    per-page and per-activity database queries.

    This function does not assess readiness,
    modify records or publish content.
    """

    # --------------------------------------------------
    # 1. Load version and parent storybook
    # --------------------------------------------------

    version = get_storybook_version(
        db=db,
        story_version_id=story_version_id,
    )

    storybook = get_storybook(
        db=db,
        storybook_id=version.storybook_id,
    )

    # --------------------------------------------------
    # 2. Load all pages
    # --------------------------------------------------

    pages = db.execute(
        select(StoryPage)
        .where(
            StoryPage.story_version_id
            == version.id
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

    # --------------------------------------------------
    # 3. Load all activities
    # --------------------------------------------------

    activities = db.execute(
        select(StoryActivity)
        .where(
            StoryActivity.story_version_id
            == version.id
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

    # --------------------------------------------------
    # 4. Load all fact references and supporting facts
    # --------------------------------------------------

    fact_rows = []

    if page_ids or activity_ids:

        fact_rows = db.execute(
            select(
                StoryFact,
                KnowledgeFact,
            )
            .outerjoin(
                KnowledgeFact,
                StoryFact.knowledge_fact_id
                == KnowledgeFact.id,
            )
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
            .order_by(
                StoryFact.created_at,
                StoryFact.id,
            )
            .execution_options(
                populate_existing=True
            )
        ).all()

    page_fact_references = defaultdict(list)

    activity_fact_references = defaultdict(list)

    serialized_facts = {}

    for reference, fact in fact_rows:

        if fact is None:

            raise StorybookQueryError(
                "A storybook fact references "
                "missing knowledge."
            )

        # Reuse serialized fact data when the
        # same knowledge fact supports multiple
        # pages or learning activities.

        if fact.id not in serialized_facts:

            serialized_facts[fact.id] = (
                StorybookKnowledgeFactResponse
                .model_validate(fact)
            )

        reference_response = (
            StorybookFactReferenceResponse(
                id=reference.id,

                knowledge_fact_id=(
                    reference.knowledge_fact_id
                ),

                story_page_id=(
                    reference.story_page_id
                ),

                story_activity_id=(
                    reference.story_activity_id
                ),

                fact_fingerprint=(
                    reference.fact_fingerprint
                ),

                created_at=reference.created_at,

                fact=serialized_facts[fact.id],
            )
        )

        if reference.story_page_id is not None:

            page_fact_references[
                reference.story_page_id
            ].append(
                reference_response
            )

        elif (
            reference.story_activity_id
            is not None
        ):

            activity_fact_references[
                reference.story_activity_id
            ].append(
                reference_response
            )

    # --------------------------------------------------
    # 5. Load all source attribution snapshots
    # --------------------------------------------------

    source_records = db.execute(
        select(StorySource)
        .where(
            or_(
                StorySource.story_version_id
                == version.id,

                StorySource.story_page_id.in_(
                    page_ids
                ),
            )
        )
        .order_by(
            StorySource.publisher_snapshot,
            StorySource.id,
        )
        .execution_options(
            populate_existing=True
        )
    ).scalars().all()

    version_source_references = []

    page_source_references = defaultdict(list)

    for reference in source_records:

        response = (
            StorybookSourceReferenceResponse
            .model_validate(reference)
        )

        if (
            reference.story_version_id
            == version.id
        ):

            version_source_references.append(
                response
            )

        elif (
            reference.story_page_id
            is not None
        ):

            page_source_references[
                reference.story_page_id
            ].append(response)

    # --------------------------------------------------
    # 6. Assemble ordered story pages
    # --------------------------------------------------

    page_responses = []

    for page in pages:

        page_response = StorybookPageResponse(
            id=page.id,

            story_version_id=(
                page.story_version_id
            ),

            page_number=page.page_number,

            page_text=page.page_text,

            illustration_prompt=(
                page.illustration_prompt
            ),

            illustration_url=(
                page.illustration_url
            ),

            alt_text=page.alt_text,

            narration_url=page.narration_url,

            narration_status=(
                page.narration_status
            ),

            fact_references=(
                page_fact_references[page.id]
            ),

            source_references=(
                page_source_references[page.id]
            ),
        )

        page_responses.append(
            page_response
        )

    # --------------------------------------------------
    # 7. Assemble learning activities
    # --------------------------------------------------

    activity_responses = []

    for activity in activities:

        activity_response = (
            StorybookActivityResponse(
                id=activity.id,

                story_version_id=(
                    activity.story_version_id
                ),

                page_id=activity.page_id,

                activity_type=(
                    activity.activity_type
                ),

                sequence=activity.sequence,

                content=activity.content,

                fact_references=(
                    activity_fact_references[
                        activity.id
                    ]
                ),
            )
        )

        activity_responses.append(
            activity_response
        )

    # --------------------------------------------------
    # 8. Assemble complete administrator response
    # --------------------------------------------------

    version_summary = (
        StorybookVersionSummaryResponse
        .model_validate(version)
        .model_dump()
    )

    storybook_summary = (
        StorybookSummaryResponse
        .model_validate(storybook)
    )

    response = StorybookVersionDetailResponse(
        **version_summary,

        storybook=storybook_summary,

        pages=page_responses,

        activities=activity_responses,

        source_references=(
            version_source_references
        ),
    )

    return response.model_dump()