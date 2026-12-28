
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


FactReviewStatus = Literal[
    "pending",
    "approved",
    "rejected",
]

FactReviewDecision = Literal[
    "approved",
    "rejected",
]


class KnowledgeFactResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    destination_id: UUID | None

    category_id: UUID

    knowledge_source_id: UUID

    fact_text: str

    evidence_excerpt: str

    source_locator: str | None

    review_status: FactReviewStatus

    reviewed_by: UUID | None

    reviewed_at: datetime | None

    review_notes: str | None

    created_at: datetime


class KnowledgeFactReviewRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    decision: FactReviewDecision

    review_notes: str = Field(
        min_length=10,
        max_length=5000,
    )

    @field_validator("review_notes", mode="before")
    @classmethod
    def normalize_review_notes(cls, value):

        if isinstance(value, str):
            return value.strip()

        return value


class KnowledgeFactListResponse(BaseModel):

    items: list[KnowledgeFactResponse]

    total: int

    limit: int

    offset: int

    has_more: bool


class KnowledgeFactStatisticsResponse(BaseModel):

    total: int

    pending: int

    approved: int

    rejected: int

    eligible_for_storybooks: int
