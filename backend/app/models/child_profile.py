
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Uuid

from app.database import Base


class ChildProfile(Base):
    __tablename__ = "child_profiles"

    __table_args__ = (
        UniqueConstraint(
            "parent_id",
            "profile_slot",
            name="uq_parent_profile_slot"
        ),
        CheckConstraint(
            "profile_slot IN ('A', 'B')",
            name="check_profile_slot"
        ),
        CheckConstraint(
            "age_band IN ('4-6', '7-8', '9-10')",
            name="check_age_band"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )

    parent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    profile_slot: Mapped[str] = mapped_column(
        String(1),
        nullable=False
    )

    nickname: Mapped[str] = mapped_column(
        String(40),
        nullable=False
    )

    age_band: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    avatar_appearance: Mapped[str] = mapped_column(
        String(30),
        default="explorer",
        nullable=False
    )

    outfit: Mapped[str] = mapped_column(
        String(50),
        default="default",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    parent: Mapped["Parent"] = relationship(
        back_populates="child_profiles"
    )
