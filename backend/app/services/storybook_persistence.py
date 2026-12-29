import uuid

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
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

from app.services.storybook_generation import (
    StorybookGenerationResult,
    revalidate_storybook_selection,
)

from app.services.storybook_validation import (
    validate_storybook_candidate,
)


class StorybookPersistenceError(ValueError):
    """Raised when a storybook cannot be safely persisted."""


def create_source_reference(
    db: Session,
    source: KnowledgeSource,
    story_version_id: uuid.UUID | None = None,
    story_page_id: uuid.UUID | None = None,
):
    """
    Create a source reference and preserve the
    current source attribution metadata.
    """

    if (
        (story_version_id is None)
        == (story_page_id is None)
    ):

        raise StorybookPersistenceError(
            "Exactly one story source target is required."
        )

    reference = StorySource(

        id=uuid.uuid4(),

        knowledge_source_id=source.id,

        story_version_id=story_version_id,

        story_page_id=story_page_id,

        publisher_snapshot=source.publisher,

        source_title_snapshot=source.source_title,

        source_url_snapshot=source.source_url,

        license_name_snapshot=source.license_name,

        attribution_required_snapshot=(
            source.attribution_required
        ),

        attribution_text_snapshot=(
            source.attribution_text
        ),

        permission_reviewed_at_snapshot=(
            source.permission_reviewed_at
        ),

        permission_expires_at_snapshot=(
            source.permission_expires_at
        ),
    )

    db.add(reference)

    return reference


def get_or_create_locked_storybook(
    db: Session,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    title: str,
    description: str,
) -> Storybook:
    """
    Create the logical storybook if it does not exist.

    PostgreSQL's unique constraint and ON CONFLICT
    prevent duplicate storybooks under concurrency.
    """

    statement = (

        insert(Storybook)

        .values(

            id=uuid.uuid4(),

            destination_id=destination_id,

            category_id=category_id,

            title=title,

            description=description,

            status="draft",

            created_at=datetime.now(timezone.utc),
        )

        .on_conflict_do_nothing(
            constraint="uq_storybook_destination_category"
        )
    )

    db.execute(statement)

    storybook = db.execute(

        select(Storybook)

        .where(

            Storybook.destination_id
            == destination_id,

            Storybook.category_id
            == category_id,
        )

        .with_for_update()

        .execution_options(
            populate_existing=True
        )

    ).scalar_one_or_none()

    if storybook is None:

        raise StorybookPersistenceError(
            "Could not create or lock storybook."
        )

    return storybook


def persist_storybook(
    db: Session,
    generation: StorybookGenerationResult,
) -> dict:
    """
    Persist a validated storybook as an unpublished draft.

    This function owns its database transaction.

    Use a dedicated session without unrelated,
    uncommitted changes.

    All generated pages, activities, fact references
    and source snapshots are committed atomically.
    """

    try:

        # 1. Validate generation result.

        if not isinstance(
            generation,
            StorybookGenerationResult,
        ):

            raise StorybookPersistenceError(
                "Invalid storybook generation result."
            )

        if generation.status != "validated_candidate":

            raise StorybookPersistenceError(
                "Only validated candidates may be persisted."
            )

        if not generation.validation_report.is_valid:

            raise StorybookPersistenceError(
                "Storybook failed previous validation."
            )

        if (
            not isinstance(
                generation.generated_at,
                datetime,
            )
            or generation.generated_at.tzinfo is None
            or generation.generated_at.utcoffset() is None
        ):

            raise StorybookPersistenceError(
                "Invalid generation timestamp."
            )

        if generation.generated_at > datetime.now(
            timezone.utc
        ):

            raise StorybookPersistenceError(
                "Generation timestamp cannot be in the future."
            )

        selection = generation.selection

        # Make a fresh validated copy of the candidate.
        # Do not trust mutable objects from earlier steps.

        candidate = (
            StorybookGenerationResponse.model_validate(

                generation.candidate.model_dump(
                    mode="python"
                )
            )
        )

        validate_storybook_candidate(

            candidate=candidate,

            selection=selection,
        )

        # 2. Prepare selected fact and source identifiers.

        selected_by_id = {

            fact.fact_id: fact

            for fact in selection.facts

        }

        if not selected_by_id:

            raise StorybookPersistenceError(
                "No selected knowledge facts."
            )

        source_ids = {

            fact.source_id

            for fact in selection.facts

        }

        # 3. Lock knowledge sources first.
        #
        # This follows the source-first locking order
        # used by the existing fact review service.

        sources = db.execute(

            select(KnowledgeSource)

            .where(
                KnowledgeSource.id.in_(
                    list(source_ids)
                )
            )

            .order_by(
                KnowledgeSource.id
            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        ).scalars().all()

        source_lookup = {

            source.id: source

            for source in sources
        }

        if set(source_lookup) != source_ids:

            raise StorybookPersistenceError(
                "One or more knowledge sources are missing."
            )

        # 4. Lock all selected knowledge facts.

        locked_facts = db.execute(

            select(KnowledgeFact)

            .where(
                KnowledgeFact.id.in_(
                    list(selected_by_id.keys())
                )
            )

            .order_by(
                KnowledgeFact.id
            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        ).scalars().all()

        if {

            fact.id
            for fact in locked_facts

        } != set(selected_by_id):

            raise StorybookPersistenceError(
                "One or more selected facts are missing."
            )

        # 5. Acquire shared locks on the destination
        # and learning category during persistence.

        destination = db.execute(

            select(Destination)

            .where(

                Destination.id
                == selection.destination_id
            )

            .with_for_update(read=True)

            .execution_options(
                populate_existing=True
            )

        ).scalar_one_or_none()

        if destination is None:

            raise StorybookPersistenceError(
                "Destination no longer exists."
            )

        category = db.execute(

            select(LearningCategory)

            .where(

                LearningCategory.id
                == selection.category_id
            )

            .with_for_update(read=True)

            .execution_options(
                populate_existing=True
            )

        ).scalar_one_or_none()

        if category is None:

            raise StorybookPersistenceError(
                "Learning category no longer exists."
            )

        # 6. Revalidate current knowledge while locked.

        revalidate_storybook_selection(

            db=db,

            selection=selection,
        )

        # 7. Find or create the logical storybook.

        storybook = get_or_create_locked_storybook(

            db=db,

            destination_id=selection.destination_id,

            category_id=selection.category_id,

            title=candidate.title,

            description=candidate.description,
        )

        storybook_id = storybook.id

        # 8. Allocate a concurrency-safe version number.
        #
        # The logical storybook row remains locked
        # until this transaction commits.

        latest_version = db.execute(

            select(
                func.max(
                    StoryVersion.version_number
                )
            )

            .where(

                StoryVersion.storybook_id
                == storybook_id,

                StoryVersion.age_band
                == selection.age_band,

                StoryVersion.language_code
                == selection.language_code,
            )

        ).scalar_one()

        version_number = (
            (latest_version or 0) + 1
        )

        # 9. Create the draft version.

        version_id = uuid.uuid4()

        version = StoryVersion(

            id=version_id,

            storybook_id=storybook_id,

            age_band=selection.age_band,

            language_code=selection.language_code,

            version_number=version_number,

            title=candidate.title,

            description=candidate.description,

            generated_at=generation.generated_at,

            status="draft",
        )

        db.add(version)

        db.flush()

        # 10. Store generated story pages.

        page_ids = {}

        for page in candidate.pages:

            page_id = uuid.uuid4()

            record = StoryPage(

                id=page_id,

                story_version_id=version_id,

                page_number=page.page_number,

                page_text=page.page_text,

                illustration_prompt=(
                    page.illustration_prompt
                ),

                illustration_url=None,

                alt_text=page.alt_text,

                narration_url=None,

                narration_status="not_available",
            )

            db.add(record)

            page_ids[
                page.page_number
            ] = page_id

        db.flush()

        version_source_ids = set()

        fact_reference_count = 0

        source_reference_count = 0

        # 11. Store exact page fact references and
        # page-level source attribution snapshots.

        for page in candidate.pages:

            page_id = page_ids[
                page.page_number
            ]

            page_source_ids = set()

            for fact_id in page.fact_ids:

                selected_fact = selected_by_id[
                    fact_id
                ]

                db.add(

                    StoryFact(

                        id=uuid.uuid4(),

                        knowledge_fact_id=fact_id,

                        story_page_id=page_id,

                        story_activity_id=None,

                        fact_fingerprint=(
                            selected_fact.fact_fingerprint
                        ),
                    )
                )

                fact_reference_count += 1

                page_source_ids.add(
                    selected_fact.source_id
                )

                version_source_ids.add(
                    selected_fact.source_id
                )

            for source_id in sorted(
                page_source_ids
            ):

                create_source_reference(

                    db=db,

                    source=source_lookup[
                        source_id
                    ],

                    story_page_id=page_id,
                )

                source_reference_count += 1

        # 12. Store interactive learning activities.

        activity_records = []

        for activity in candidate.activities:

            activity_id = uuid.uuid4()

            page_id = (

                page_ids[activity.page_number]

                if activity.page_number is not None

                else None
            )

            record = StoryActivity(

                id=activity_id,

                story_version_id=version_id,

                page_id=page_id,

                activity_type=activity.activity_type,

                sequence=activity.sequence,

                content={

                    "question": activity.question,

                    "options": list(
                        activity.options
                    ),

                    "correct_option_index": (
                        activity.correct_option_index
                    ),

                    "explanation": (
                        activity.explanation
                    ),
                },
            )

            db.add(record)

            activity_records.append(
                (activity_id, activity)
            )

        db.flush()

        # 13. Store exact activity fact references.

        for activity_id, activity in activity_records:

            for fact_id in activity.fact_ids:

                selected_fact = selected_by_id[
                    fact_id
                ]

                db.add(

                    StoryFact(

                        id=uuid.uuid4(),

                        knowledge_fact_id=fact_id,

                        story_page_id=None,

                        story_activity_id=activity_id,

                        fact_fingerprint=(
                            selected_fact.fact_fingerprint
                        ),
                    )
                )

                fact_reference_count += 1

                version_source_ids.add(
                    selected_fact.source_id
                )

        # 14. Store version-level source references.
        #
        # Includes sources used by both pages
        # and learning activities.

        for source_id in sorted(
            version_source_ids
        ):

            create_source_reference(

                db=db,

                source=source_lookup[source_id],

                story_version_id=version_id,
            )

            source_reference_count += 1

        db.flush()

        # 15. Perform final knowledge revalidation.
        #
        # This also detects permissions that expired
        # while the transaction was processing.

        revalidate_storybook_selection(

            db=db,

            selection=selection,
        )

        result = {

            "storybook_id": str(storybook_id),

            "story_version_id": str(version_id),

            "destination_id": str(
                selection.destination_id
            ),

            "destination": (
                selection.destination_name
            ),

            "category_id": str(
                selection.category_id
            ),

            "category": (
                selection.category_name
            ),

            "title": candidate.title,

            "age_band": selection.age_band,

            "language_code": selection.language_code,

            "version_number": version_number,

            "status": "draft",

            "page_count": len(candidate.pages),

            "activity_count": len(
                candidate.activities
            ),

            "fact_reference_count": (
                fact_reference_count
            ),

            "source_reference_count": (
                source_reference_count
            ),

            "distinct_source_count": len(
                version_source_ids
            ),

            "requires_human_review": True,
        }

        # 16. Commit the complete draft atomically.

        db.commit()

        return result

    except Exception:

        db.rollback()

        raise