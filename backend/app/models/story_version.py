
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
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
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    storybook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("storybooks.id", ondelete="CASCADE"),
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

    status: Mapped[str] = mapped_column(
        String(20),
        default="draft",
        nullable=False,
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
