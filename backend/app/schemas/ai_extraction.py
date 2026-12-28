
from pydantic import BaseModel, ConfigDict, Field

from app.services.knowledge_extraction import (
    MAX_FACT_LENGTH,
    MAX_EVIDENCE_LENGTH,
    MAX_FACTS_PER_PAGE,
)


class FactCandidate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    fact_text: str = Field(
        min_length=1,
        max_length=MAX_FACT_LENGTH,
        description="One factual statement supported by the source.",
    )

    evidence_excerpt: str = Field(
        min_length=1,
        max_length=MAX_EVIDENCE_LENGTH,
        description="Exact supporting excerpt from the supplied text.",
    )


class FactExtractionResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    facts: list[FactCandidate] = Field(
        max_length=MAX_FACTS_PER_PAGE,
        description="Candidate facts extracted from the supplied material.",
    )
