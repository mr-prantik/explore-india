import uuid

from dataclasses import dataclass
from datetime import datetime, timezone

from pydantic import ValidationError

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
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

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.fact_review import (
    is_fact_eligible_for_storybooks,
)

from app.services.storybook_knowledge import (
    StorybookFact,
    StorybookKnowledgeSelection,
    generate_fact_fingerprint,
)

from app.services.storybook_validation import (
    StorybookValidationReport,
    validate_storybook_candidate,
)


class StorybookReadinessError(ValueError):
    """Raised when stored storybook content is not ready."""


@dataclass(frozen=True)
class StorybookReadinessResult:

    storybook_id: uuid.UUID

    story_version_id: uuid.UUID

    age_band: str

    language_code: str

    fact_ids: tuple[uuid.UUID, ...]

    source_ids: tuple[uuid.UUID, ...]

    validation_report: StorybookValidationReport

    checked_at: datetime


def validate_source_snapshot(
    reference: StorySource,
    source: KnowledgeSource,
):
    """
    Verify that stored source attribution metadata
    matches the current source.

    Historical permission timestamps are preserved
    as audit information, not current authorization.
    """

    expected = {

        "publisher_snapshot": source.publisher,

        "source_title_snapshot": source.source_title,

        "source_url_snapshot": source.source_url,

        "license_name_snapshot": source.license_name,

        "attribution_required_snapshot": (
            source.attribution_required
        ),

        "attribution_text_snapshot": (
            source.attribution_text
        ),
    }

    for field, current_value in expected.items():

        stored_value = getattr(
            reference,
            field,
        )

        if stored_value != current_value:

            raise StorybookReadinessError(
                f"Source metadata changed: {field}."
            )

    reviewed_at = (
        reference.permission_reviewed_at_snapshot
    )

    if (
        not isinstance(reviewed_at, datetime)
        or reviewed_at.tzinfo is None
        or reviewed_at.utcoffset() is None
    ):

        raise StorybookReadinessError(
            "Source permission audit snapshot is missing "
            "or invalid."
        )


def validate_storybook_readiness(
    db: Session,
    story_version_id: uuid.UUID,
    require_illustrations: bool = False,
) -> StorybookReadinessResult:
    """
    Reconstruct and validate an existing storybook version.

    This service performs read-only database operations.

    It does not transition review statuses, approve
    content, publish storybooks, commit or roll back.

    Callers requiring atomic review or publication
    must acquire the appropriate database locks.
    """

    now = datetime.now(timezone.utc)

    # 1. Load storybook version.

    version = db.get(

        StoryVersion,

        story_version_id,

        populate_existing=True,
    )

    if version is None:

        raise StorybookReadinessError(
            "Storybook version was not found."
        )

    # 2. Validate version metadata.

    if not version.title or not version.title.strip():

        raise StorybookReadinessError(
            "Storybook version title is missing."
        )

    if (
        not version.description
        or not version.description.strip()
    ):

        raise StorybookReadinessError(
            "Storybook version description is missing."
        )

    if (
        not isinstance(version.generated_at, datetime)
        or version.generated_at.tzinfo is None
        or version.generated_at.utcoffset() is None
        or version.generated_at > now
    ):

        raise StorybookReadinessError(
            "Storybook generation timestamp is invalid."
        )

    # 3. Load parent storybook and learning context.

    storybook = db.get(

        Storybook,

        version.storybook_id,

        populate_existing=True,
    )

    if storybook is None:

        raise StorybookReadinessError(
            "Parent storybook was not found."
        )

    destination = db.get(

        Destination,

        storybook.destination_id,

        populate_existing=True,
    )

    if destination is None or not destination.is_active:

        raise StorybookReadinessError(
            "Storybook destination is missing or inactive."
        )

    category = db.get(

        LearningCategory,

        storybook.category_id,

        populate_existing=True,
    )

    if category is None:

        raise StorybookReadinessError(
            "Storybook learning category is missing."
        )

    # 4. Load pages and activities.

    pages = db.execute(

        select(StoryPage)

        .where(

            StoryPage.story_version_id
            == story_version_id
        )

        .order_by(
            StoryPage.page_number
        )

        .execution_options(
            populate_existing=True
        )

    ).scalars().all()

    activities = db.execute(

        select(StoryActivity)

        .where(

            StoryActivity.story_version_id
            == story_version_id
        )

        .order_by(
            StoryActivity.sequence
        )

        .execution_options(
            populate_existing=True
        )

    ).scalars().all()

    if not pages:

        raise StorybookReadinessError(
            "Storybook has no pages."
        )

    if not activities:

        raise StorybookReadinessError(
            "Storybook has no learning activities."
        )

    pages_by_id = {

        page.id: page

        for page in pages
    }

    page_ids = list(
        pages_by_id.keys()
    )

    activity_ids = [
        activity.id
        for activity in activities
    ]

    # 5. Verify illustration readiness when required.

    if require_illustrations:

        for page in pages:

            if (
                not isinstance(page.illustration_url, str)
                or not page.illustration_url.strip()
            ):

                raise StorybookReadinessError(
                    f"Page {page.page_number} "
                    "has no illustration."
                )

    # 6. Load exact fact references.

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

        .execution_options(
            populate_existing=True
        )

    ).scalars().all()

    if not fact_references:

        raise StorybookReadinessError(
            "Storybook has no supporting fact references."
        )

    fact_ids = {

        reference.knowledge_fact_id

        for reference in fact_references
    }

    # 7. Reload every referenced fact and source.

    rows = db.execute(

        select(
            KnowledgeFact,
            KnowledgeSource,
        )

        .join(

            KnowledgeSource,

            KnowledgeFact.knowledge_source_id
            == KnowledgeSource.id,
        )

        .where(

            KnowledgeFact.id.in_(
                list(fact_ids)
            )
        )

        .execution_options(
            populate_existing=True
        )

    ).all()

    facts_by_id = {}

    sources_by_id = {}

    selected_facts = []

    for fact, source in rows:

        if fact.destination_id != storybook.destination_id:

            raise StorybookReadinessError(
                "Supporting fact has an incorrect destination."
            )

        if fact.category_id != storybook.category_id:

            raise StorybookReadinessError(
                "Supporting fact has an incorrect category."
            )

        if not is_fact_eligible_for_storybooks(

            fact,

            source,

            now=now,
        ):

            raise StorybookReadinessError(
                f"Supporting fact {fact.id} "
                "is no longer eligible."
            )

        facts_by_id[fact.id] = fact

        sources_by_id[source.id] = source

        selected_facts.append(

            StorybookFact(

                fact_id=fact.id,

                fact_text=fact.fact_text,

                fact_fingerprint=(
                    generate_fact_fingerprint(fact)
                ),

                source_id=source.id,

                source_url=source.source_url,

                publisher=source.publisher,

                source_title=source.source_title,

                attribution_required=(
                    source.attribution_required
                ),

                attribution_text=(
                    source.attribution_text
                ),
            )
        )

    if set(facts_by_id) != fact_ids:

        raise StorybookReadinessError(
            "One or more supporting facts "
            "or sources are missing."
        )

    # 8. Validate every stored fingerprint.

    page_fact_ids = {

        page_id: []

        for page_id in page_ids
    }

    activity_fact_ids = {

        activity_id: []

        for activity_id in activity_ids
    }

    for reference in fact_references:

        fact = facts_by_id[
            reference.knowledge_fact_id
        ]

        current_fingerprint = (
            generate_fact_fingerprint(fact)
        )

        if (
            reference.fact_fingerprint
            != current_fingerprint
        ):

            raise StorybookReadinessError(
                f"Supporting fact {fact.id} "
                "has changed since storybook generation."
            )

        if reference.story_page_id is not None:

            page_fact_ids[
                reference.story_page_id
            ].append(
                fact.id
            )

        else:

            activity_fact_ids[
                reference.story_activity_id
            ].append(
                fact.id
            )

    # 9. Load source attribution references.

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

        .execution_options(
            populate_existing=True
        )

    ).scalars().all()

    version_source_ids = set()

    page_source_ids = {

        page_id: set()

        for page_id in page_ids
    }

    for reference in source_references:

        source = sources_by_id.get(
            reference.knowledge_source_id
        )

        if source is None:

            raise StorybookReadinessError(
                "Unexpected source attribution reference."
            )

        validate_source_snapshot(
            reference,
            source,
        )

        if reference.story_version_id is not None:

            version_source_ids.add(
                source.id
            )

        else:

            page_source_ids[
                reference.story_page_id
            ].add(
                source.id
            )

    if version_source_ids != set(sources_by_id):

        raise StorybookReadinessError(
            "Storybook version has incomplete "
            "source attribution."
        )

    for page in pages:

        expected_sources = {

            facts_by_id[
                fact_id
            ].knowledge_source_id

            for fact_id in page_fact_ids[
                page.id
            ]
        }

        if page_source_ids[page.id] != expected_sources:

            raise StorybookReadinessError(
                f"Page {page.page_number} has incomplete "
                "or inconsistent source attribution."
            )

    # 10. Reconstruct the stored storybook candidate.

    candidate_pages = []

    for page in pages:

        candidate_pages.append({

            "page_number": page.page_number,

            "page_text": page.page_text,

            "illustration_prompt": (
                page.illustration_prompt
            ),

            "alt_text": page.alt_text,

            "fact_ids": page_fact_ids[
                page.id
            ],
        })

    candidate_activities = []

    required_activity_fields = {

        "question",

        "options",

        "correct_option_index",

        "explanation",
    }

    for activity in activities:

        if not isinstance(activity.content, dict):

            raise StorybookReadinessError(
                "Invalid stored activity content."
            )

        if set(activity.content) != required_activity_fields:

            raise StorybookReadinessError(
                "Stored activity fields are invalid."
            )

        page_number = None

        if activity.page_id is not None:

            page = pages_by_id.get(
                activity.page_id
            )

            if page is None:

                raise StorybookReadinessError(
                    "Activity references a page from "
                    "another storybook version."
                )

            page_number = page.page_number

        candidate_activities.append({

            "sequence": activity.sequence,

            "page_number": page_number,

            "activity_type": activity.activity_type,

            "question": activity.content[
                "question"
            ],

            "options": activity.content[
                "options"
            ],

            "correct_option_index": activity.content[
                "correct_option_index"
            ],

            "explanation": activity.content[
                "explanation"
            ],

            "fact_ids": activity_fact_ids[
                activity.id
            ],
        })

    try:

        candidate = (
            StorybookGenerationResponse.model_validate({

                "title": version.title,

                "description": version.description,

                "pages": candidate_pages,

                "activities": candidate_activities,
            })
        )

    except ValidationError as exc:

        raise StorybookReadinessError(
            "Stored storybook structure is invalid."
        ) from exc

    # 11. Reconstruct current knowledge selection.

    selection = StorybookKnowledgeSelection(

        destination_id=destination.id,

        destination_name=destination.name,

        category_id=category.id,

        category_name=category.name,

        age_band=version.age_band,

        language_code=version.language_code,

        facts=tuple(
            selected_facts
        ),

        selected_at=now,
    )

    # 12. Reapply comprehensive candidate validation.

    report = validate_storybook_candidate(

        candidate=candidate,

        selection=selection,
    )

    return StorybookReadinessResult(

        storybook_id=storybook.id,

        story_version_id=version.id,

        age_band=version.age_band,

        language_code=version.language_code,

        fact_ids=tuple(
            sorted(fact_ids)
        ),

        source_ids=tuple(
            sorted(sources_by_id)
        ),

        validation_report=report,

        checked_at=datetime.now(timezone.utc),
    )