
import uuid

from sqlalchemy import (
    ForeignKey,
    Integer,
    JSON,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class StoryActivity(Base):
    __tablename__ = "story_activities"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    story_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("story_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    page_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("story_pages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    activity_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    content: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )

    sequence: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    story_version = relationship("StoryVersion")

    page = relationship("StoryPage")
