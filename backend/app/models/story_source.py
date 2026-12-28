
import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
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
