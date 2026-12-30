import uuid

from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    UniqueConstraint,
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.database import Base


if TYPE_CHECKING:

    from app.models.story_version import StoryVersion

    from app.models.illustration_asset import (
        IllustrationAsset,
    )


class StoryPage(Base):

    __tablename__ = "story_pages"

    __table_args__ = (
        UniqueConstraint(
            "story_version_id",
            "page_number",
            name="uq_story_page_number",
        ),
    )

    # Identity

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    story_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "story_versions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # Page content

    page_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    page_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Illustration metadata

    illustration_prompt: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    illustration_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    # Accessibility

    alt_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Narration metadata

    narration_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    narration_status: Mapped[str] = mapped_column(
        String(20),
        default="not_available",
        nullable=False,
    )

    # Relationships

    story_version: Mapped["StoryVersion"] = relationship(
        "StoryVersion",
        back_populates="pages",
    )

    illustration_assets: Mapped[
        list["IllustrationAsset"]
    ] = relationship(
        "IllustrationAsset",
        back_populates="story_page",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )