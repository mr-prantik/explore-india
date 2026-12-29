import uuid

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Destination,
    LearningCategory,
    KnowledgeFact,
    KnowledgeSource,
)

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.ai.storybook_base import (
    StorybookAIProvider,
)

from app.services.fact_review import (
    is_fact_eligible_for_storybooks,
)

from app.services.storybook_config import (
    DEFAULT_LANGUAGE,
    get_age_band_config,
    validate_storybook_language,
)

from app.services.storybook_knowledge import (
    StorybookKnowledgeSelection,
    select_storybook_knowledge,
    generate_fact_fingerprint,
)

from app.services.storybook_validation import (
    StorybookValidationReport,
    validate_storybook_candidate,
)


class StorybookGenerationError(RuntimeError):
    """Raised when storybook generation cannot be completed."""


class StorybookKnowledgeChangedError(
    StorybookGenerationError
):
    """
    Raised when selected knowledge becomes invalid
    or changes during storybook generation.
    """


@dataclass(frozen=True)
class StorybookGenerationResult:

    selection: StorybookKnowledgeSelection

    candidate: StorybookGenerationResponse

    validation_report: StorybookValidationReport

    generated_at: datetime

    status: str = "validated_candidate"

    requires_human_review: bool = True


def revalidate_storybook_selection(
    db: Session,
    selection: StorybookKnowledgeSelection,
) -> None:
    """
    Verify that previously selected facts and their
    source permissions remain valid.

    This function does not commit or roll back.

    Callers must manage transaction boundaries and
    use a fresh database read where appropriate.

    This is a point-in-time eligibility check.
    """

    if not isinstance(
        selection,
        StorybookKnowledgeSelection,
    ):

        raise StorybookKnowledgeChangedError(
            "Invalid knowledge selection."
        )

    config = get_age_band_config(
        selection.age_band
    )

    validate_storybook_language(
        selection.language_code
    )

    if not selection.facts:

        raise StorybookKnowledgeChangedError(
            "Knowledge selection is empty."
        )

    if len(selection.facts) > config.max_context_facts:

        raise StorybookKnowledgeChangedError(
            "Knowledge selection exceeds the "
            "age-specific context limit."
        )

    selected_by_id = {
        fact.fact_id: fact
        for fact in selection.facts
    }

    if len(selected_by_id) != len(selection.facts):

        raise StorybookKnowledgeChangedError(
            "Duplicate knowledge fact identifiers."
        )

    # 1. Verify that the destination is still valid.

    destination = db.get(

        Destination,

        selection.destination_id,

        populate_existing=True,
    )

    if destination is None:

        raise StorybookKnowledgeChangedError(
            "Storybook destination no longer exists."
        )

    if not destination.is_active:

        raise StorybookKnowledgeChangedError(
            "Storybook destination is no longer active."
        )

    if destination.name != selection.destination_name:

        raise StorybookKnowledgeChangedError(
            "Destination name changed during generation."
        )

    # 2. Verify the selected learning category.

    category = db.get(

        LearningCategory,

        selection.category_id,

        populate_existing=True,
    )

    if category is None:

        raise StorybookKnowledgeChangedError(
            "Learning category no longer exists."
        )

    if category.name != selection.category_name:

        raise StorybookKnowledgeChangedError(
            "Learning category changed during generation."
        )

    # 3. Reload every selected fact and source.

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
                list(selected_by_id.keys())
            )
        )

        .execution_options(
            populate_existing=True
        )

    ).all()

    if len(rows) != len(selected_by_id):

        raise StorybookKnowledgeChangedError(
            "One or more selected knowledge facts "
            "or sources no longer exist."
        )

    # Evaluate all facts against the same timestamp.

    now = datetime.now(timezone.utc)

    current_fact_ids = set()

    # 4. Verify each selected fact independently.

    for fact, source in rows:

        selected_fact = selected_by_id.get(
            fact.id
        )

        if selected_fact is None:

            raise StorybookKnowledgeChangedError(
                "Unexpected knowledge fact returned."
            )

        current_fact_ids.add(
            fact.id
        )

        # Destination and category association.

        if fact.destination_id != selection.destination_id:

            raise StorybookKnowledgeChangedError(
                "Knowledge fact destination changed."
            )

        if fact.category_id != selection.category_id:

            raise StorybookKnowledgeChangedError(
                "Knowledge fact category changed."
            )

        # Original knowledge source identity.

        if fact.knowledge_source_id != selected_fact.source_id:

            raise StorybookKnowledgeChangedError(
                "Knowledge fact source changed."
            )

        if source.id != selected_fact.source_id:

            raise StorybookKnowledgeChangedError(
                "Knowledge source identity changed."
            )

        # Current human approval and source permissions.

        if not is_fact_eligible_for_storybooks(

            fact,

            source,

            now=now,
        ):

            raise StorybookKnowledgeChangedError(
                f"Knowledge fact {fact.id} "
                "is no longer eligible for storybooks."
            )

        # Exact factual content and provenance.

        current_fingerprint = generate_fact_fingerprint(
            fact
        )

        if (
            current_fingerprint
            != selected_fact.fact_fingerprint
        ):

            raise StorybookKnowledgeChangedError(
                f"Knowledge fact {fact.id} "
                "was modified during generation."
            )

        if fact.fact_text != selected_fact.fact_text:

            raise StorybookKnowledgeChangedError(
                "Selected fact text does not match "
                "the current knowledge fact."
            )

        # Source metadata and attribution requirements.

        if source.source_url != selected_fact.source_url:

            raise StorybookKnowledgeChangedError(
                "Knowledge source URL changed."
            )

        if source.publisher != selected_fact.publisher:

            raise StorybookKnowledgeChangedError(
                "Knowledge source publisher changed."
            )

        if source.source_title != selected_fact.source_title:

            raise StorybookKnowledgeChangedError(
                "Knowledge source title changed."
            )

        if (
            source.attribution_required
            != selected_fact.attribution_required
        ):

            raise StorybookKnowledgeChangedError(
                "Source attribution requirements changed."
            )

        if (
            source.attribution_text
            != selected_fact.attribution_text
        ):

            raise StorybookKnowledgeChangedError(
                "Source attribution information changed."
            )

    # 5. Confirm every selected fact was revalidated.

    if current_fact_ids != set(selected_by_id):

        raise StorybookKnowledgeChangedError(
            "Knowledge selection could not be "
            "fully revalidated."
        )


def generate_storybook_candidate(
    db: Session,
    provider: StorybookAIProvider,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    age_band: str,
    language_code: str = DEFAULT_LANGUAGE,
) -> StorybookGenerationResult:
    """
    Execute the complete storybook generation workflow.

    This service:
    - selects approved educational knowledge,
    - revalidates knowledge before AI processing,
    - generates a structured storybook candidate,
    - performs automated candidate validation,
    - revalidates knowledge after generation.

    This service performs no database writes,
    approvals or publication operations.

    Use a dedicated database session because this
    function manages read transaction boundaries.

    The caller owns the AI provider and is responsible
    for closing it.
    """

    try:

        # 1. Select relevant approved knowledge.

        selection = select_storybook_knowledge(

            db=db,

            destination_id=destination_id,

            category_id=category_id,

            age_band=age_band,

            language_code=language_code,
        )

        # Close the knowledge selection read transaction.

        db.rollback()

        # 2. Revalidate knowledge in a new transaction.

        revalidate_storybook_selection(

            db=db,

            selection=selection,
        )

        # Do not hold open a database transaction
        # during an external AI request.

        db.rollback()

        # 3. Generate the storybook candidate.

        candidate = provider.generate_storybook(
            selection
        )

        # 4. Independently validate Gemini output.

        validation_report = validate_storybook_candidate(

            candidate=candidate,

            selection=selection,
        )

        # 5. Revalidate all selected knowledge after
        # completing the external AI request.

        revalidate_storybook_selection(

            db=db,

            selection=selection,
        )

        # End the final read transaction.

        db.rollback()

        # 6. Return the validated, unpublished candidate.

        return StorybookGenerationResult(

            selection=selection,

            candidate=candidate,

            validation_report=validation_report,

            generated_at=datetime.now(timezone.utc),

            status="validated_candidate",

            requires_human_review=True,
        )

    except Exception:

        db.rollback()

        raise