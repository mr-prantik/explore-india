
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeSourceResponse(BaseModel):
    id: UUID
    publisher: str
    source_title: str
    source_url: str

    license_info: str | None
    policy_url: str | None

    verification_status: str
    retrieved_at: datetime

    robots_checked_at: datetime | None
    robots_allowed: bool | None

    review_notes: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class KnowledgeSourceReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")

    license_info: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
    )

    policy_url: str | None = Field(
        default=None,
        max_length=1000,
    )

    review_notes: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
    )
