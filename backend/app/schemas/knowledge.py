
from datetime import datetime, timezone
from uuid import UUID
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    AwareDatetime,
    field_validator,
    model_validator,
)


class KnowledgeSourceResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID
    publisher: str
    source_title: str
    source_url: str

    # Licensing documentation

    license_name: str | None
    license_info: str | None
    policy_url: str | None

    # Explicit usage permissions

    automated_retrieval_allowed: bool | None
    ai_processing_allowed: bool | None
    evidence_storage_allowed: bool | None
    educational_adaptation_allowed: bool | None
    commercial_use_allowed: bool | None

    # Attribution requirements

    attribution_required: bool | None
    attribution_text: str | None

    # Permission lifecycle

    permission_reviewed_at: datetime | None
    permission_expires_at: datetime | None

    # Source verification

    verification_status: str
    retrieved_at: datetime

    # Robots policy

    robots_checked_at: datetime | None
    robots_allowed: bool | None

    # Administrator audit

    review_notes: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None


class KnowledgeSourceReviewRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    decision: Literal["approved", "rejected"]

    # Licensing documentation

    license_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    license_info: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
    )

    policy_url: str | None = Field(
        default=None,
        min_length=1,
        max_length=1000,
    )

    # Explicit usage permissions

    automated_retrieval_allowed: StrictBool | None = None

    ai_processing_allowed: StrictBool | None = None

    evidence_storage_allowed: StrictBool | None = None

    educational_adaptation_allowed: StrictBool | None = None

    commercial_use_allowed: StrictBool | None = None

    # Attribution requirements

    attribution_required: StrictBool | None = None

    attribution_text: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
    )

    # Optional permission expiration

    permission_expires_at: AwareDatetime | None = None

    # Administrator review notes

    review_notes: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
    )

    @field_validator(
        "license_name",
        "license_info",
        "policy_url",
        "attribution_text",
        "review_notes",
        mode="before",
    )
    @classmethod
    def normalize_text_fields(cls, value):

        if isinstance(value, str):

            return value.strip()

        return value

    @model_validator(mode="after")
    def validate_approval_requirements(self):

        # Rejection must remain possible even when
        # licensing permissions are unknown or expired.

        if self.decision == "rejected":

            return self

        # Required licensing documentation

        required_documentation = {
            "license_name": self.license_name,
            "license_info": self.license_info,
            "policy_url": self.policy_url,
            "review_notes": self.review_notes,
        }

        for field_name, value in (
            required_documentation.items()
        ):

            if not value:

                raise ValueError(
                    f"{field_name} is required "
                    "for source approval."
                )

        # Explicit permission requirements

        required_permissions = {
            "automated_retrieval_allowed":
                self.automated_retrieval_allowed,

            "ai_processing_allowed":
                self.ai_processing_allowed,

            "evidence_storage_allowed":
                self.evidence_storage_allowed,

            "educational_adaptation_allowed":
                self.educational_adaptation_allowed,

            "commercial_use_allowed":
                self.commercial_use_allowed,
        }

        for field_name, value in (
            required_permissions.items()
        ):

            if value is not True:

                raise ValueError(
                    f"{field_name} must be explicitly "
                    "True for source approval."
                )

        # Attribution must be explicitly established.

        if self.attribution_required is None:

            raise ValueError(
                "Attribution requirements must "
                "be explicitly documented."
            )

        if (
            self.attribution_required is True
            and not self.attribution_text
        ):

            raise ValueError(
                "Attribution text is required "
                "when attribution is mandatory."
            )

        # Permission expiry must be in the future.

        if self.permission_expires_at is not None:

            now = datetime.now(timezone.utc)

            if self.permission_expires_at <= now:

                raise ValueError(
                    "Permission expiration must "
                    "be in the future."
                )

        return self
