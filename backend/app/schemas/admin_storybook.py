from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)


# ======================================================
# SHARED TYPES
# ======================================================


AgeBand = Literal[
    "4-6",
    "7-8",
    "9-10",
]


LanguageCode = Literal["en"]


StorybookStatus = Literal[
    "draft",
    "published",
]


StoryVersionStatus = Literal[
    "draft",
    "pending_review",
    "approved",
    "rejected",
    "published",
    "withdrawn",
]


ReviewDecision = Literal[
    "approved",
    "rejected",
]


LifecycleOperation = Literal[
    "submit",
    "approve",
    "reject",
    "publish",
    "withdraw",
]


ReviewNotes = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=10,
        max_length=5000,
    ),
]


WithdrawalReason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=10,
        max_length=5000,
    ),
]


# ======================================================
# BASE SCHEMAS
# ======================================================


class AdminStorybookRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )


class AdminStorybookResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )


# ======================================================
# GENERATION REQUEST
# ======================================================


class StorybookGenerationRequest(
    AdminStorybookRequest
):

    destination_id: UUID

    category_id: UUID

    age_band: AgeBand

    language_code: LanguageCode = "en"


# ======================================================
# ADMINISTRATOR REVIEW REQUEST
# ======================================================


class StorybookReviewRequest(
    AdminStorybookRequest
):

    decision: ReviewDecision

    review_notes: ReviewNotes


# ======================================================
# WITHDRAWAL REQUEST
# ======================================================


class StorybookWithdrawalRequest(
    AdminStorybookRequest
):

    withdrawal_reason: WithdrawalReason


# ======================================================
# STORYBOOK SUMMARY
# ======================================================


class StorybookSummaryResponse(
    AdminStorybookResponse
):

    id: UUID

    destination_id: UUID

    category_id: UUID

    title: str

    description: str

    cover_image: str | None

    status: StorybookStatus

    created_at: datetime


# ======================================================
# STORYBOOK PAGINATED LIST
# ======================================================


class StorybookListResponse(
    AdminStorybookResponse
):

    items: list[StorybookSummaryResponse]

    total: int = Field(ge=0)

    limit: int = Field(
        ge=1,
        le=100,
    )

    offset: int = Field(ge=0)

    has_more: bool


# ======================================================
# STORYBOOK VERSION SUMMARY
# ======================================================


class StorybookVersionSummaryResponse(
    AdminStorybookResponse
):

    id: UUID

    storybook_id: UUID

    age_band: AgeBand

    language_code: str

    version_number: int = Field(ge=1)

    title: str | None

    description: str | None

    status: StoryVersionStatus

    created_at: datetime

    generated_at: datetime | None

    submitted_at: datetime | None

    reviewed_by: UUID | None

    reviewed_at: datetime | None

    review_notes: str | None

    approved_content_fingerprint: str | None

    published_by: UUID | None

    published_at: datetime | None

    withdrawn_by: UUID | None

    withdrawn_at: datetime | None

    withdrawal_reason: str | None


# ======================================================
# STORYBOOK VERSION PAGINATED LIST
# ======================================================


class StorybookVersionListResponse(
    AdminStorybookResponse
):

    items: list[
        StorybookVersionSummaryResponse
    ]

    total: int = Field(ge=0)

    limit: int = Field(
        ge=1,
        le=100,
    )

    offset: int = Field(ge=0)

    has_more: bool


# ======================================================
# KNOWLEDGE FACT DETAILS
# ======================================================


class StorybookKnowledgeFactResponse(
    AdminStorybookResponse
):

    id: UUID

    destination_id: UUID

    category_id: UUID

    knowledge_source_id: UUID

    fact_text: str

    evidence_excerpt: str

    source_locator: str

    review_status: str

    reviewed_by: UUID | None

    reviewed_at: datetime | None

    review_notes: str | None

    created_at: datetime


# ======================================================
# STORYBOOK FACT TRACEABILITY
# ======================================================


class StorybookFactReferenceResponse(
    AdminStorybookResponse
):

    id: UUID

    knowledge_fact_id: UUID

    story_page_id: UUID | None

    story_activity_id: UUID | None

    fact_fingerprint: str

    created_at: datetime

    fact: StorybookKnowledgeFactResponse


# ======================================================
# SOURCE ATTRIBUTION SNAPSHOTS
# ======================================================


class StorybookSourceReferenceResponse(
    AdminStorybookResponse
):

    id: UUID

    knowledge_source_id: UUID

    story_version_id: UUID | None

    story_page_id: UUID | None

    publisher_snapshot: str | None

    source_title_snapshot: str | None

    source_url_snapshot: str | None

    license_name_snapshot: str | None

    attribution_required_snapshot: bool | None

    attribution_text_snapshot: str | None

    permission_reviewed_at_snapshot: datetime | None

    permission_expires_at_snapshot: datetime | None


# ======================================================
# STORYBOOK PAGE DETAILS
# ======================================================


class StorybookPageResponse(
    AdminStorybookResponse
):

    id: UUID

    story_version_id: UUID

    page_number: int

    page_text: str

    illustration_prompt: str | None

    illustration_url: str | None

    alt_text: str | None

    narration_url: str | None

    narration_status: str

    fact_references: list[
        StorybookFactReferenceResponse
    ]

    source_references: list[
        StorybookSourceReferenceResponse
    ]


# ======================================================
# LEARNING ACTIVITY DETAILS
# ======================================================


class StorybookActivityResponse(
    AdminStorybookResponse
):

    id: UUID

    story_version_id: UUID

    page_id: UUID | None

    activity_type: str

    sequence: int

    content: dict[str, Any]

    fact_references: list[
        StorybookFactReferenceResponse
    ]


# ======================================================
# COMPLETE STORYBOOK VERSION DETAILS
# ======================================================


class StorybookVersionDetailResponse(
    StorybookVersionSummaryResponse
):

    storybook: StorybookSummaryResponse

    pages: list[
        StorybookPageResponse
    ]

    activities: list[
        StorybookActivityResponse
    ]

    source_references: list[
        StorybookSourceReferenceResponse
    ]


# ======================================================
# DRAFT GENERATION RESPONSE
# ======================================================


class StorybookGenerationResponse(
    AdminStorybookResponse
):

    storybook_id: UUID

    story_version_id: UUID

    destination_id: UUID

    destination: str

    category_id: UUID

    category: str

    title: str

    age_band: AgeBand

    language_code: str

    version_number: int = Field(ge=1)

    status: Literal["draft"]

    page_count: int = Field(ge=0)

    activity_count: int = Field(ge=0)

    fact_reference_count: int = Field(ge=0)

    source_reference_count: int = Field(ge=0)

    distinct_source_count: int = Field(ge=0)

    requires_human_review: Literal[True]


# ======================================================
# STORYBOOK READINESS RESPONSE
# ======================================================


class StorybookReadinessResponse(
    AdminStorybookResponse
):

    storybook_id: UUID

    story_version_id: UUID

    age_band: AgeBand

    language_code: str

    is_ready: bool

    require_illustrations: bool

    issues: list[str]

    page_count: int | None = Field(
        default=None,
        ge=0,
    )

    activity_count: int | None = Field(
        default=None,
        ge=0,
    )

    page_word_counts: list[int] = Field(
        default_factory=list,
    )

    distinct_fact_count: int | None = Field(
        default=None,
        ge=0,
    )

    fact_ids: list[UUID] = Field(
        default_factory=list,
    )

    source_ids: list[UUID] = Field(
        default_factory=list,
    )

    checked_at: datetime

    requires_human_review: Literal[True] = True


# ======================================================
# STORYBOOK CONTENT INTEGRITY RESPONSE
# ======================================================


class StorybookIntegrityResponse(
    AdminStorybookResponse
):

    story_version_id: UUID

    status: StoryVersionStatus

    approved_content_fingerprint: str | None

    current_content_fingerprint: str | None

    fingerprint_matches: bool

    integrity_status: Literal[
        "verified",
        "missing_approval",
        "mismatch",
        "invalid_content",
    ]

    checked_at: datetime

    message: str


# ======================================================
# STORYBOOK LIFECYCLE OPERATION RESPONSE
# ======================================================


class StorybookLifecycleResponse(
    AdminStorybookResponse
):

    storybook_id: UUID

    story_version_id: UUID

    version_number: int = Field(ge=1)

    age_band: AgeBand

    language_code: str

    operation: LifecycleOperation

    previous_status: StoryVersionStatus

    status: StoryVersionStatus

    storybook_status: StorybookStatus

    administrator_id: UUID

    performed_at: datetime

    replaced_version_id: UUID | None