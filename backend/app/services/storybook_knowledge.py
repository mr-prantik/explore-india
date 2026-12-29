import hashlib
import json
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

from app.services.fact_review import (
    is_fact_eligible_for_storybooks,
)

from app.services.storybook_config import (
    get_age_band_config,
    validate_storybook_language,
    DEFAULT_LANGUAGE,
)


class StorybookKnowledgeError(ValueError):
    """Raised when storybook knowledge cannot be selected."""


class InsufficientKnowledgeError(StorybookKnowledgeError):
    """Raised when no eligible knowledge facts are available."""


@dataclass(frozen=True)
class StorybookFact:

    fact_id: uuid.UUID

    fact_text: str

    fact_fingerprint: str

    source_id: uuid.UUID

    source_url: str

    publisher: str

    source_title: str

    attribution_required: bool

    attribution_text: str | None


@dataclass(frozen=True)
class StorybookKnowledgeSelection:

    destination_id: uuid.UUID

    destination_name: str

    category_id: uuid.UUID

    category_name: str

    age_band: str

    language_code: str

    facts: tuple[StorybookFact, ...]

    selected_at: datetime


def generate_fact_fingerprint(
    fact: KnowledgeFact,
) -> str:
    """
    Generate a deterministic SHA-256 fingerprint
    of the supporting fact's content and provenance.

    If the fact content changes, the fingerprint
    changes and dependent storybooks can be flagged
    for revalidation.
    """

    payload = {

        "fingerprint_version": 1,

        "fact_id": str(fact.id),

        "destination_id": (
            str(fact.destination_id)
            if fact.destination_id is not None
            else None
        ),

        "category_id": str(fact.category_id),

        "knowledge_source_id": str(
            fact.knowledge_source_id
        ),

        "fact_text": fact.fact_text,

        "evidence_excerpt": fact.evidence_excerpt,

        "source_locator": fact.source_locator,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def normalize_fact_key(
    fact_text: str,
) -> str:
    """Normalize facts for exact duplicate detection."""

    return " ".join(
        fact_text.split()
    ).casefold()


def select_storybook_knowledge(
    db: Session,
    destination_id: uuid.UUID,
    category_id: uuid.UUID,
    age_band: str,
    language_code: str = DEFAULT_LANGUAGE,
) -> StorybookKnowledgeSelection:
    """
    Select approved knowledge for storybook generation.

    This function performs read-only database operations.

    Selected facts remain subject to permission and
    fingerprint revalidation before AI processing,
    persistence and publication.
    """

    config = get_age_band_config(
        age_band
    )

    language_code = validate_storybook_language(
        language_code
    )

    # 1. Validate destination.

    destination = db.get(
        Destination,
        destination_id,
        populate_existing=True,
    )

    if destination is None:

        raise StorybookKnowledgeError(
            "Destination was not found."
        )

    if not destination.is_active:

        raise StorybookKnowledgeError(
            "Destination is inactive."
        )

    # 2. Validate learning category.

    category = db.get(
        LearningCategory,
        category_id,
        populate_existing=True,
    )

    if category is None:

        raise StorybookKnowledgeError(
            "Learning category was not found."
        )

    # 3. Query relevant approved facts.

    statement = (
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
            KnowledgeFact.destination_id
            == destination_id,

            KnowledgeFact.category_id
            == category_id,

            KnowledgeFact.review_status
            == "approved",

            KnowledgeSource.verification_status
            == "approved",

            KnowledgeSource.robots_allowed.is_(True),
        )
        .order_by(
            KnowledgeFact.created_at.desc(),
            KnowledgeFact.id.asc(),
        )
        .execution_options(
            populate_existing=True,
            yield_per=100,
        )
    )

    selected_facts = []

    seen_fact_keys = set()

    rows = db.execute(statement)

    try:

        # 4. Validate every candidate independently.

        for fact, source in rows:

            if fact.destination_id != destination_id:
                continue

            if fact.category_id != category_id:
                continue

            if not is_fact_eligible_for_storybooks(
                fact,
                source,
            ):
                continue

            fact_key = normalize_fact_key(
                fact.fact_text
            )

            if not fact_key:
                continue

            if fact_key in seen_fact_keys:
                continue

            # 5. Preserve provenance and attribution.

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

            seen_fact_keys.add(fact_key)

            # 6. Enforce age-specific context limit.

            if len(selected_facts) >= config.max_context_facts:
                break

    finally:

        rows.close()

    if not selected_facts:

        raise InsufficientKnowledgeError(
            "No eligible approved knowledge facts "
            "are available for this destination and category."
        )

    # 7. Return an immutable knowledge selection.

    return StorybookKnowledgeSelection(

        destination_id=destination_id,

        destination_name=destination.name,

        category_id=category_id,

        category_name=category.name,

        age_band=age_band,

        language_code=language_code,

        facts=tuple(selected_facts),

        selected_at=datetime.now(timezone.utc),
    )


def build_ai_fact_context(
    selection: StorybookKnowledgeSelection,
) -> list[dict]:
    """
    Build a minimal factual context for the AI provider.

    Internal source evidence, audit records and permission
    declarations are not included in the model input.
    """

    return [
        {
            "fact_id": str(fact.fact_id),
            "fact_text": fact.fact_text,
        }
        for fact in selection.facts
    ]