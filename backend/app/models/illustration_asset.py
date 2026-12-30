import uuid

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.database import Base


class IllustrationAsset(Base):

    __tablename__ = "illustration_assets"

    __table_args__ = (

        CheckConstraint(
            "review_status IN "
            "('pending', 'approved', 'rejected')",
            name="check_illustration_review_status",
        ),

        CheckConstraint(
            "content_type IN "
            "('image/png', 'image/jpeg', 'image/webp')",
            name="check_illustration_content_type",
        ),

        CheckConstraint(
            "size_bytes > 0 "
            "AND size_bytes <= 5242880",
            name="check_illustration_size",
        ),

        CheckConstraint(
            "width > 0 AND width <= 2048 "
            "AND height > 0 AND height <= 2048",
            name="check_illustration_dimensions",
        ),

        CheckConstraint(
            "length(sha256_digest) = 64",
            name="check_illustration_sha256",
        ),

        CheckConstraint(
            "length(page_context_fingerprint) = 64",
            name="check_illustration_context_fingerprint",
        ),

        CheckConstraint(
            "config_version >= 1",
            name="check_illustration_config_version",
        ),

        CheckConstraint(
            """
            review_status = 'pending'
            OR (
                reviewed_at IS NOT NULL
                AND review_notes IS NOT NULL
                AND length(trim(review_notes)) > 0
            )
            """,
            name="check_illustration_review_audit",
        ),

        CheckConstraint(
            """
            is_attached = false
            OR review_status = 'approved'
            """,
            name="check_illustration_attachment",
        ),

        Index(
            "uq_attached_illustration_per_page",
            "story_page_id",
            unique=True,
            postgresql_where=text(
                "is_attached = true"
            ),
        ),

    )

    # Identity and page association

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    story_page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "story_pages.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # Storage metadata

    storage_backend: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    storage_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        index=True,
    )

    sha256_digest: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    content_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    width: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    height: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # AI generation provenance

    provider_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    prompt_snapshot: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    page_context_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    config_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Accessibility

    alt_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Administrator review

    review_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False,
        index=True,
    )

    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "parents.id",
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

    # Page attachment

    is_attached: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )

    # Timestamps

    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships

    story_page = relationship(
        "StoryPage",
        back_populates="illustration_assets",
    )