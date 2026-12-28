
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PassportStampResponse(BaseModel):
    id: UUID
    child_profile_id: UUID
    state_name: str
    score: int
    total_questions: int
    awarded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PassportResponse(BaseModel):
    child_profile_id: UUID
    stamps: list[PassportStampResponse]


class QuizSubmissionResponse(BaseModel):
    state_name: str
    score: int = Field(ge=0)
    total_questions: int = Field(gt=0)
    passed: bool
    stamp_awarded: bool
    message: str
