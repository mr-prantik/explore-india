import uuid

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    UniqueConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class StorySource(Base):
    __tablename__ = "story_sources"

    __table_args__ = (
        CheckConstraint(
            """
            (story_version_id IS NOT NULL AND story_page_id IS NULL)
            OR
            (story_version_id IS NULL AND story_page_id IS NOT NULL)
            """,
            name="check_story_source_target",
        ),
        UniqueConstraint(
            "knowledge_source_id",
            "story_version_id",
            name="uq_source_story_version",
        ),
        UniqueConstraint(
            "knowledge_source_id",
            "story_page_id",
            name="uq_source_story_page",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    knowledge_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    story_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("story_versions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    story_page_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("story_pages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    publisher_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    source_title_snapshot: Mapped[str | None] = mapped_column(
        String(300),
        nullable=True,
    )

    source_url_snapshot: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    license_name_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    attribution_required_snapshot: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )

    attribution_text_snapshot: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    permission_reviewed_at_snapshot: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    permission_expires_at_snapshot: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )