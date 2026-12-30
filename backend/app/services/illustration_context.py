import uuid

from datetime import datetime, timezone

from pydantic import ValidationError

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models import (
    Destination,
    LearningCategory,
    KnowledgeFact,
    KnowledgeSource,
    Storybook,
    StoryVersion,
    StoryPage,
    StoryFact,
    StorySource,
)

from app.services.fact_review import (
    is_fact_eligible_for_storybooks,
)

from app.services.storybook_knowledge import (
    generate_fact_fingerprint,
)

from app.services.storybook_readiness import (
    validate_storybook_readiness,
    validate_source_snapshot,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationSupportingFact,
)


class IllustrationContextError(ValueError):
    """Raised when trusted illustration context is invalid."""


class IllustrationPageNotFoundError(
    IllustrationContextError
):
    """Raised when the requested story page is missing."""


def load_illustration_page_context(
    db: Session,
    story_page_id: uuid.UUID,
    require_draft: bool = True,
) -> IllustrationPageContext:
    """
    Load trusted illustration context from PostgreSQL.

    The default generation workflow requires an editable
    draft storybook version.

    This service performs read-only operations. It does
    not commit, roll back, generate images or approve
    illustrations.

    Callers requiring atomic persistence must acquire
    the appropriate database locks before calling it.
    """

    if not isinstance(
        story_page_id,
        uuid.UUID,
    ):

        raise IllustrationContextError(
            "Valid story page identifier required."
        )

    if type(require_draft) is not bool:

        raise IllustrationContextError(
            "Draft requirement must be a boolean."
        )

    # 1. Retrieve story page.

    page = db.get(

        StoryPage,

        story_page_id,

        populate_existing=True,
    )

    if page is None:

        raise IllustrationPageNotFoundError(
            "Storybook page was not found."
        )

    initial_version_id = (
        page.story_version_id
    )

    # 2. Retrieve storybook version.

    version = db.get(

        StoryVersion,

        initial_version_id,

        populate_existing=True,
    )

    if version is None:

        raise IllustrationContextError(
            "Storybook version was not found."
        )

    if require_draft and version.status != "draft":

        raise IllustrationContextError(
            "Illustrations can be generated only "
            "for draft storybook versions."
        )

    # 3. Reapply existing storybook readiness validation.
    #
    # Illustrations are not required because this service
    # is preparing illustration generation.

    try:

        readiness = validate_storybook_readiness(

            db=db,

            story_version_id=initial_version_id,

            require_illustrations=False,
        )

    except ValueError as exc:

        raise IllustrationContextError(
            "Storybook knowledge or content "
            "failed readiness validation."
        ) from exc

    if not readiness.validation_report.is_valid:

        raise IllustrationContextError(
            "Storybook validation report "
            "contains unresolved issues."
        )

    # 4. Refresh page and version after readiness checks.

    page = db.get(

        StoryPage,

        story_page_id,

        populate_existing=True,
    )

    if page is None:

        raise IllustrationPageNotFoundError(
            "Storybook page was not found."
        )

    if page.story_version_id != initial_version_id:

        raise IllustrationContextError(
            "Storybook page association changed "
            "during context loading."
        )

    version = db.get(

        StoryVersion,

        initial_version_id,

        populate_existing=True,
    )

    if version is None:

        raise IllustrationContextError(
            "Storybook version no longer exists."
        )

    if require_draft and version.status != "draft":

        raise IllustrationContextError(
            "Storybook is no longer an editable draft."
        )

    if (

        readiness.story_version_id != version.id

        or readiness.storybook_id
        != version.storybook_id

        or readiness.age_band != version.age_band

        or readiness.language_code
        != version.language_code

    ):

        raise IllustrationContextError(
            "Storybook version context changed "
            "during readiness validation."
        )

    # 5. Retrieve parent storybook.

    storybook = db.get(

        Storybook,

        version.storybook_id,

        populate_existing=True,
    )

    if storybook is None:

        raise IllustrationContextError(
            "Parent storybook was not found."
        )

    # 6. Retrieve destination.

    destination = db.get(

        Destination,

        storybook.destination_id,

        populate_existing=True,
    )

    if (
        destination is None
        or not destination.is_active
    ):

        raise IllustrationContextError(
            "Storybook destination is missing "
            "or inactive."
        )

    # 7. Retrieve learning category.

    category = db.get(

        LearningCategory,

        storybook.category_id,

        populate_existing=True,
    )

    if category is None:

        raise IllustrationContextError(
            "Storybook learning category was not found."
        )

    # 8. Retrieve facts associated with this exact page.
    #
    # Outer joins allow missing fact/source records
    # to be explicitly detected.

    rows = db.execute(

        select(

            StoryFact,

            KnowledgeFact,

            KnowledgeSource,
        )

        .outerjoin(

            KnowledgeFact,

            StoryFact.knowledge_fact_id
            == KnowledgeFact.id,
        )

        .outerjoin(

            KnowledgeSource,

            KnowledgeFact.knowledge_source_id
            == KnowledgeSource.id,
        )

        .where(

            StoryFact.story_page_id
            == story_page_id
        )

        .order_by(
            StoryFact.knowledge_fact_id
        )

        .execution_options(
            populate_existing=True
        )

    ).all()

    if not rows:

        raise IllustrationContextError(
            "Storybook page has no supporting facts."
        )

    now = datetime.now(
        timezone.utc
    )

    supporting_facts = []

    sources_by_id = {}

    seen_fact_ids = set()

    # 9. Revalidate each page-specific fact.

    for reference, fact, source in rows:

        if (
            reference.story_page_id
            != story_page_id
            or reference.story_activity_id
            is not None
        ):

            raise IllustrationContextError(
                "Invalid page fact association."
            )

        if fact is None:

            raise IllustrationContextError(
                "Supporting knowledge fact is missing."
            )

        if source is None:

            raise IllustrationContextError(
                "Supporting knowledge source is missing."
            )

        if (
            reference.knowledge_fact_id != fact.id
            or fact.knowledge_source_id != source.id
        ):

            raise IllustrationContextError(
                "Supporting knowledge association "
                "is inconsistent."
            )

        if fact.id in seen_fact_ids:

            raise IllustrationContextError(
                "Duplicate supporting fact reference."
            )

        if fact.id not in readiness.fact_ids:

            raise IllustrationContextError(
                "Unexpected page fact reference."
            )

        if source.id not in readiness.source_ids:

            raise IllustrationContextError(
                "Unexpected knowledge source reference."
            )

        if fact.destination_id != destination.id:

            raise IllustrationContextError(
                "Supporting fact belongs to "
                "a different destination."
            )

        if fact.category_id != category.id:

            raise IllustrationContextError(
                "Supporting fact belongs to "
                "a different learning category."
            )

        if not is_fact_eligible_for_storybooks(

            fact,

            source,

            now=now,
        ):

            raise IllustrationContextError(
                "Supporting knowledge fact is "
                "no longer eligible for storybooks."
            )

        current_fingerprint = generate_fact_fingerprint(
            fact
        )

        if (

            reference.fact_fingerprint

            != current_fingerprint

        ):

            raise IllustrationContextError(
                "Supporting knowledge fact has changed "
                "since storybook generation."
            )

        supporting_facts.append(

            {

                "fact_id": fact.id,

                "knowledge_source_id": source.id,

                "fact_fingerprint": current_fingerprint,

                "fact_text": fact.fact_text,
            }

        )

        sources_by_id[source.id] = source

        seen_fact_ids.add(
            fact.id
        )

    # 10. Verify page-level source attribution.

    source_references = db.execute(

        select(
            StorySource
        )

        .where(

            StorySource.story_page_id
            == story_page_id
        )

        .execution_options(
            populate_existing=True
        )

    ).scalars().all()

    actual_source_ids = set()

    for reference in source_references:

        if (

            reference.story_page_id != story_page_id

            or reference.story_version_id is not None

        ):

            raise IllustrationContextError(
                "Invalid page source attribution reference."
            )

        source = sources_by_id.get(
            reference.knowledge_source_id
        )

        if source is None:

            raise IllustrationContextError(
                "Unexpected page source attribution."
            )

        if source.id in actual_source_ids:

            raise IllustrationContextError(
                "Duplicate page source attribution."
            )

        try:

            validate_source_snapshot(

                reference,

                source,
            )

        except ValueError as exc:

            raise IllustrationContextError(
                "Page source attribution metadata "
                "has changed."
            ) from exc

        actual_source_ids.add(
            source.id
        )

    if actual_source_ids != set(
        sources_by_id
    ):

        raise IllustrationContextError(
            "Page source attribution is incomplete."
        )

    # 11. Construct the trusted immutable context.

    try:

        fact_objects = tuple(

            IllustrationSupportingFact(
                **data
            )

            for data in supporting_facts
        )

        context = IllustrationPageContext(

            storybook_id=storybook.id,

            story_version_id=version.id,

            story_page_id=page.id,

            destination_id=destination.id,

            category_id=category.id,

            destination_name=destination.name,

            category_name=category.name,

            age_band=version.age_band,

            language_code=version.language_code,

            page_number=page.page_number,

            page_text=page.page_text,

            illustration_prompt=(
                page.illustration_prompt
            ),

            supporting_facts=fact_objects,
        )

    except ValidationError as exc:

        raise IllustrationContextError(
            "Stored illustration context is invalid."
        ) from exc

    return context