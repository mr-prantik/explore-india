
"""Create initial Explore India database schema.

Revision ID: 1fd3c6527144
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "1fd3c6527144"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Parents
    op.create_table(
        "parents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_parents_email", "parents", ["email"], unique=True)

    # Child profiles
    op.create_table(
        "child_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("parents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_slot", sa.String(1), nullable=False),
        sa.Column("nickname", sa.String(40), nullable=False),
        sa.Column("age_band", sa.String(10), nullable=False),
        sa.Column("avatar_appearance", sa.String(30), nullable=False),
        sa.Column("outfit", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("parent_id", "profile_slot",
                            name="uq_parent_profile_slot"),
        sa.CheckConstraint("profile_slot IN ('A', 'B')",
                           name="check_profile_slot"),
        sa.CheckConstraint("age_band IN ('4-6', '7-8', '9-10')",
                           name="check_age_band"),
    )
    op.create_index("ix_child_profiles_parent_id",
                    "child_profiles", ["parent_id"])

    # Email verification
    op.create_table(
        "email_verification_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("parents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_used", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_email_verification_tokens_parent_id",
                    "email_verification_tokens", ["parent_id"])

    # Passport stamps
    op.create_table(
        "passport_stamps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("child_profile_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("child_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state_name", sa.String(50), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("awarded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("child_profile_id", "state_name",
                            name="uq_child_state_passport_stamp"),
    )
    op.create_index("ix_passport_stamps_child_profile_id",
                    "passport_stamps", ["child_profile_id"])

    # Quiz attempts
    op.create_table(
        "quiz_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("child_profile_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("child_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state_name", sa.String(50), nullable=False),
        sa.Column("age_band", sa.String(10), nullable=False),
        sa.Column("question_ids", sa.JSON(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_quiz_attempts_child_profile_id",
                    "quiz_attempts", ["child_profile_id"])

    # Destinations
    op.create_table(
        "destinations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("destination_type", sa.String(30), nullable=False),
        sa.Column("is_playable", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_destinations_slug", "destinations", ["slug"])

    # Learning categories
    op.create_table(
        "learning_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("icon", sa.String(50), nullable=False),
    )
    op.create_index("ix_learning_categories_slug",
                    "learning_categories", ["slug"])


def downgrade() -> None:
    op.drop_index("ix_learning_categories_slug", table_name="learning_categories")
    op.drop_table("learning_categories")

    op.drop_index("ix_destinations_slug", table_name="destinations")
    op.drop_table("destinations")

    op.drop_index("ix_quiz_attempts_child_profile_id", table_name="quiz_attempts")
    op.drop_table("quiz_attempts")

    op.drop_index("ix_passport_stamps_child_profile_id", table_name="passport_stamps")
    op.drop_table("passport_stamps")

    op.drop_index("ix_email_verification_tokens_parent_id",
                  table_name="email_verification_tokens")
    op.drop_table("email_verification_tokens")

    op.drop_index("ix_child_profiles_parent_id", table_name="child_profiles")
    op.drop_table("child_profiles")

    op.drop_index("ix_parents_email", table_name="parents")
    op.drop_table("parents")
