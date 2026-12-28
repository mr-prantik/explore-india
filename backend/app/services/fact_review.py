
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.destination import Destination
from app.models.knowledge_fact import KnowledgeFact
from app.models.knowledge_source import KnowledgeSource
from app.models.learning_category import LearningCategory
from app.models.parent import Parent

from app.services.knowledge_retrieval import (
    validate_source_url,
)


class FactNotFoundError(ValueError):
    pass


class FactReviewError(ValueError):
    pass


VALID_STATUSES = {
    "pending",
    "approved",
    "rejected",
}

VALID_DECISIONS = {
    "approved",
    "rejected",
}


def list_knowledge_facts(
    db: Session,
    destination_id: UUID | None = None,
    category_id: UUID | None = None,
    knowledge_source_id: UUID | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
):

    if not 1 <= limit <= 100:
        raise FactReviewError(
            "Limit must be between 1 and 100."
        )

    if offset < 0:
        raise FactReviewError(
            "Offset cannot be negative."
        )

    if status is not None and status not in VALID_STATUSES:
        raise FactReviewError(
            "Invalid review status."
        )

    filters = []

    if destination_id is not None:

        filters.append(
            KnowledgeFact.destination_id == destination_id
        )

    if category_id is not None:

        filters.append(
            KnowledgeFact.category_id == category_id
        )

    if knowledge_source_id is not None:

        filters.append(
            KnowledgeFact.knowledge_source_id
            == knowledge_source_id
        )

    if status is not None:

        filters.append(
            KnowledgeFact.review_status == status
        )

    total = db.execute(
        select(func.count(KnowledgeFact.id))
        .where(*filters)
    ).scalar_one()

    facts = db.execute(
        select(KnowledgeFact)
        .where(*filters)
        .order_by(
            KnowledgeFact.created_at.desc(),
            KnowledgeFact.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).scalars().all()

    return {
        "items": facts,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(facts) < total,
    }


def get_knowledge_fact(
    db: Session,
    fact_id: UUID,
):

    fact = db.get(
        KnowledgeFact,
        fact_id,
    )

    if fact is None:

        raise FactNotFoundError(
            "Knowledge fact not found."
        )

    return fact


def validate_source_for_approval(
    source: KnowledgeSource | None,
):

    if source is None:

        raise FactReviewError(
            "Original knowledge source not found."
        )

    if source.verification_status != "approved":

        raise FactReviewError(
            "Original knowledge source is not approved."
        )

    if source.robots_allowed is not True:

        raise FactReviewError(
            "Source robots permission is not confirmed."
        )

    required_fields = (
        source.license_info,
        source.policy_url,
        source.review_notes,
        source.reviewed_at,
        source.robots_checked_at,
    )

    if not all(required_fields):

        raise FactReviewError(
            "Source approval documentation is incomplete."
        )

    if not validate_source_url(source.source_url):

        raise FactReviewError(
            "Source URL is no longer configured."
        )


def review_knowledge_fact(
    db: Session,
    fact_id: UUID,
    decision: str,
    review_notes: str,
    reviewed_by: UUID,
):

    try:

        if decision not in VALID_DECISIONS:

            raise FactReviewError(
                "Decision must be approved or rejected."
            )

        if not isinstance(review_notes, str):

            raise FactReviewError(
                "Review notes are required."
            )

        notes = review_notes.strip()

        if not 10 <= len(notes) <= 5000:

            raise FactReviewError(
                "Review notes must contain "
                "between 10 and 5000 characters."
            )

        reviewer = db.get(
            Parent,
            reviewed_by,
        )

        if reviewer is None or not reviewer.is_verified:

            raise FactReviewError(
                "Verified reviewer account required."
            )

        # Read the fact to identify its source.

        initial_fact = get_knowledge_fact(
            db=db,
            fact_id=fact_id,
        )

        source_id = initial_fact.knowledge_source_id

        # Lock the source before locking the fact.
        # This follows the persistence service's
        # source-first locking strategy.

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

        fact = db.execute(
            select(KnowledgeFact)
            .where(
                KnowledgeFact.id == fact_id
            )
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        ).scalar_one_or_none()

        if fact is None:

            raise FactNotFoundError(
                "Knowledge fact not found."
            )

        if fact.knowledge_source_id != source_id:

            raise FactReviewError(
                "Knowledge source changed during review."
            )

        if decision == "approved":

            validate_source_for_approval(source)

            if not fact.fact_text.strip():

                raise FactReviewError(
                    "Fact text is missing."
                )

            if not fact.evidence_excerpt.strip():

                raise FactReviewError(
                    "Supporting evidence is missing."
                )

            if fact.source_locator != source.source_url:

                raise FactReviewError(
                    "Fact source reference does not match "
                    "the approved source."
                )

            if fact.destination_id is None:

                raise FactReviewError(
                    "Fact has no associated destination."
                )

            destination = db.get(
                Destination,
                fact.destination_id,
            )

            if (
                destination is None
                or not destination.is_active
            ):

                raise FactReviewError(
                    "Fact destination is missing or inactive."
                )

            category = db.get(
                LearningCategory,
                fact.category_id,
            )

            if category is None:

                raise FactReviewError(
                    "Learning category not found."
                )

        fact.review_status = decision

        fact.reviewed_by = reviewed_by

        fact.reviewed_at = datetime.now(
            timezone.utc
        )

        fact.review_notes = notes

        db.commit()

        db.refresh(fact)

        return fact

    except Exception:

        db.rollback()

        raise


def get_knowledge_fact_statistics(
    db: Session,
):

    rows = db.execute(
        select(
            KnowledgeFact.review_status,
            func.count(KnowledgeFact.id),
        )
        .group_by(
            KnowledgeFact.review_status
        )
    ).all()

    counts = {
        "pending": 0,
        "approved": 0,
        "rejected": 0,
    }

    for status, count in rows:

        if status in counts:

            counts[status] = count

    candidates = db.execute(
        select(
            KnowledgeFact,
            KnowledgeSource,
        )
        .join(
            KnowledgeSource,
            KnowledgeFact.knowledge_source_id
            == KnowledgeSource.id,
        )
        .join(
            Destination,
            KnowledgeFact.destination_id
            == Destination.id,
        )
        .where(
            KnowledgeFact.review_status == "approved",
            KnowledgeSource.verification_status == "approved",
            KnowledgeSource.robots_allowed.is_(True),
            Destination.is_active.is_(True),
            KnowledgeFact.reviewed_at.is_not(None),
            KnowledgeFact.review_notes.is_not(None),
        )
    ).all()

    eligible_count = 0

    for fact, source in candidates:

        try:

            validate_source_for_approval(source)

        except FactReviewError:

            continue

        if (
            fact.fact_text.strip()
            and fact.evidence_excerpt.strip()
            and fact.review_notes.strip()
            and fact.source_locator == source.source_url
        ):

            eligible_count += 1

    return {
        "total": sum(counts.values()),
        "pending": counts["pending"],
        "approved": counts["approved"],
        "rejected": counts["rejected"],
        "eligible_for_storybooks": eligible_count,
    }
