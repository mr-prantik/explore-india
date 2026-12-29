import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class StoryVersion(Base):
    __tablename__ = "story_versions"

    __table_args__ = (

        UniqueConstraint(
            "storybook_id",
            "age_band",
            "language_code",
            "version_number",
            name="uq_story_version_age_language",
        ),

        CheckConstraint(
            "age_band IN ('4-6', '7-8', '9-10')",
            name="check_story_version_age_band",
        ),

        CheckConstraint(
            "version_number >= 1",
            name="check_story_version_number",
        ),

        CheckConstraint(
            """
            status IN (
                'draft',
                'pending_review',
                'approved',
                'rejected',
                'published',
                'withdrawn'
            )
            """,
            name="check_story_version_status",
        ),

        CheckConstraint(
            """
            status = 'draft'
            OR submitted_at IS NOT NULL
            """,
            name="check_story_version_submission",
        ),

        CheckConstraint(
            """
            status NOT IN (
                'approved',
                'rejected',
                'published',
                'withdrawn'
            )
            OR (
                reviewed_at IS NOT NULL
                AND review_notes IS NOT NULL
                AND length(trim(review_notes)) > 0
            )
            """,
            name="check_story_version_review",
        ),

        CheckConstraint(
            """
            status NOT IN ('published', 'withdrawn')
            OR published_at IS NOT NULL
            """,
            name="check_story_version_publication",
        ),

        CheckConstraint(
            """
            status != 'withdrawn'
            OR (
                withdrawn_at IS NOT NULL
                AND withdrawal_reason IS NOT NULL
                AND length(trim(withdrawal_reason)) > 0
            )
            """,
            name="check_story_version_withdrawal",
        ),

        Index(
            "uq_published_story_version",
            "storybook_id",
            "age_band",
            "language_code",
            unique=True,
            postgresql_where=text(
                "status = 'published'"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    storybook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "storybooks.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    age_band: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    language_code: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    title: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="draft",
        nullable=False,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "parents.id",
            name="fk_story_version_reviewed_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    review_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    approved_content_fingerprint: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    published_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "parents.id",
            name="fk_story_version_published_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    withdrawn_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "parents.id",
            name="fk_story_version_withdrawn_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    withdrawn_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    withdrawal_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    storybook = relationship(
        "Storybook",
        back_populates="versions",
    )

    pages = relationship(
        "StoryPage",
        back_populates="story_version",
        cascade="all, delete-orphan",
        order_by="StoryPage.page_number",
    )