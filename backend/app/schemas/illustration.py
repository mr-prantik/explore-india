from typing import Annotated, Literal

from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)

from app.services.storybook_illustration_config import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_WIDTH,
    MAX_IMAGE_HEIGHT,
)


IllustrationContentType = Literal[
    "image/png",
    "image/jpeg",
    "image/webp",
]


IllustrationReviewStatus = Literal[
    "pending",
    "approved",
    "rejected",
]


SHA256Digest = Annotated[
    str,
    StringConstraints(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    ),
]


class IllustrationGenerationRequest(BaseModel):
    """
    Request an illustration for an existing storybook page.

    The backend derives generation context from the
    database and trusted illustration configuration.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    story_page_id: UUID


class IllustrationAssetResponse(BaseModel):
    """
    Administrator-facing illustration metadata.

    Does not expose private filesystem locations
    or raw storage keys.
    """

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
    )

    id: UUID

    story_page_id: UUID

    sha256_digest: SHA256Digest

    content_type: IllustrationContentType

    size_bytes: int = Field(
        gt=0,
        le=MAX_IMAGE_BYTES,
        strict=True,
    )

    width: int = Field(
        gt=0,
        le=MAX_IMAGE_WIDTH,
        strict=True,
    )

    height: int = Field(
        gt=0,
        le=MAX_IMAGE_HEIGHT,
        strict=True,
    )

    provider_name: str = Field(
        min_length=1,
        max_length=100,
    )

    model_name: str = Field(
        min_length=1,
        max_length=200,
    )

    page_context_fingerprint: SHA256Digest

    config_version: int = Field(
        ge=1,
        strict=True,
    )

    alt_text: str | None = None

    review_status: IllustrationReviewStatus

    reviewed_by: UUID | None = None

    reviewed_at: AwareDatetime | None = None

    review_notes: str | None = None

    is_attached: StrictBool

    generated_at: AwareDatetime

    created_at: AwareDatetime

    @model_validator(mode="after")
    def validate_asset_state(self):

        if (
            self.is_attached
            and self.review_status != "approved"
        ):

            raise ValueError(
                "Only approved illustrations may "
                "be attached to a storybook page."
            )

        if self.review_status != "pending":

            if self.reviewed_at is None:

                raise ValueError(
                    "Reviewed illustration requires "
                    "a review timestamp."
                )

            if (
                not self.review_notes
                or not self.review_notes.strip()
            ):

                raise ValueError(
                    "Reviewed illustration requires "
                    "review notes."
                )

        return self


class IllustrationGenerationResponse(BaseModel):
    """
    Result of successful illustration generation.

    A newly generated illustration is always pending
    administrator review and remains unattached.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    status: Literal[
        "generated_candidate"
    ] = "generated_candidate"

    requires_human_review: Literal[True] = True

    asset: IllustrationAssetResponse

    @model_validator(mode="after")
    def validate_generated_candidate(self):

        if self.asset.review_status != "pending":

            raise ValueError(
                "New illustrations must have "
                "pending review status."
            )

        if self.asset.is_attached:

            raise ValueError(
                "New illustrations must not be attached."
            )

        if any(
            value is not None
            for value in (
                self.asset.reviewed_by,
                self.asset.reviewed_at,
                self.asset.review_notes,
            )
        ):

            raise ValueError(
                "New illustrations must not contain "
                "administrator review information."
            )

        return self