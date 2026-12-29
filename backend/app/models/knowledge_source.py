
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    publisher: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    source_title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )

    source_url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # -----------------------------------------
    # Licensing documentation
    # -----------------------------------------

    license_info: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    license_name: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    policy_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    # -----------------------------------------
    # Explicit content usage permissions
    # -----------------------------------------

    automated_retrieval_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    ai_processing_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    evidence_storage_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    educational_adaptation_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    commercial_use_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    # -----------------------------------------
    # Attribution requirements
    # -----------------------------------------

    attribution_required: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    attribution_text: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    # -----------------------------------------
    # Permission review lifecycle
    # -----------------------------------------

    permission_reviewed_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    permission_expires_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # -----------------------------------------
    # Automated retrieval and robots policy
    # -----------------------------------------

    robots_checked_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    robots_allowed: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    # -----------------------------------------
    # Administrator review and audit
    # -----------------------------------------

    review_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    reviewed_by: Mapped[
        uuid.UUID | None
    ] = mapped_column(
        Uuid,
        ForeignKey(
            "parents.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    reviewed_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    verification_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )
