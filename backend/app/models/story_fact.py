import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class StoryFact(Base):
    __tablename__ = "story_facts"

    __table_args__ = (
        CheckConstraint(
            """
            (
                story_page_id IS NOT NULL
                AND story_activity_id IS NULL
            )
            OR
            (
                story_page_id IS NULL
                AND story_activity_id IS NOT NULL
            )
            """,
            name="check_story_fact_target",
        ),

        UniqueConstraint(
            "knowledge_fact_id",
            "story_page_id",
            name="uq_story_fact_page",
        ),

        UniqueConstraint(
            "knowledge_fact_id",
            "story_activity_id",
            name="uq_story_fact_activity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    knowledge_fact_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "knowledge_facts.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    story_page_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "story_pages.id",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    story_activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "story_activities.id",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    fact_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    knowledge_fact = relationship("KnowledgeFact")

    story_page = relationship("StoryPage")

    story_activity = relationship("StoryActivity")