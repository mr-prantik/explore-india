
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChildProfileCreate(BaseModel):
    profile_slot: Literal["A", "B"]
    nickname: str = Field(min_length=1, max_length=40)
    age_band: Literal["4-6", "7-8", "9-10"]

    avatar_appearance: str = Field(
        default="explorer",
        max_length=30
    )

    outfit: str = Field(
        default="default",
        max_length=50
    )


class ChildProfileResponse(BaseModel):
    id: UUID
    profile_slot: str
    nickname: str
    age_band: str
    avatar_appearance: str
    outfit: str

    model_config = ConfigDict(from_attributes=True)
