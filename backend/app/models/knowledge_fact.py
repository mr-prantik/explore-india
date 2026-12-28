
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class KnowledgeFact(Base):
    __tablename__ = "knowledge_facts"

    __table_args__ = (
        CheckConstraint(
            "review_status IN ('pending', 'approved', 'rejected')",
            name="check_knowledge_fact_review_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    destination_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("destinations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    knowledge_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    fact_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    evidence_excerpt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source_locator: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    review_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )

    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "parents.id",
            name="fk_knowledge_facts_reviewed_by",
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

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    destination = relationship("Destination")
    category = relationship("LearningCategory")
    knowledge_source = relationship("KnowledgeSource")
