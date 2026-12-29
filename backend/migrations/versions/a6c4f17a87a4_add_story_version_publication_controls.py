"""add story version publication controls

Revision ID: a6c4f17a87a4
Revises: 7cca01e9902b
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6c4f17a87a4"

down_revision: Union[str, Sequence[str], None] = (
    "7cca01e9902b"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # 1. Add lifecycle audit fields.

    op.add_column(
        "story_versions",
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "reviewed_by",
            sa.Uuid(),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "review_notes",
            sa.Text(),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "published_by",
            sa.Uuid(),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "withdrawn_by",
            sa.Uuid(),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "withdrawn_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "story_versions",
        sa.Column(
            "withdrawal_reason",
            sa.Text(),
            nullable=True,
        ),
    )

    # 2. Create named administrator foreign keys.

    op.create_foreign_key(
        "fk_story_version_reviewed_by",
        "story_versions",
        "parents",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_foreign_key(
        "fk_story_version_published_by",
        "story_versions",
        "parents",
        ["published_by"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_foreign_key(
        "fk_story_version_withdrawn_by",
        "story_versions",
        "parents",
        ["withdrawn_by"],
        ["id"],
        ondelete="SET NULL",
    )

    # 3. Enforce permitted lifecycle statuses.

    op.create_check_constraint(
        "check_story_version_status",
        "story_versions",
        """
        status IN (
            'draft',
            'pending_review',
            'approved',
            'rejected',
            'published',
            'withdrawn'
        )
        """,
    )

    # 4. Require submission audit information.

    op.create_check_constraint(
        "check_story_version_submission",
        "story_versions",
        """
        status = 'draft'
        OR submitted_at IS NOT NULL
        """,
    )

    # 5. Require review audit information.

    op.create_check_constraint(
        "check_story_version_review",
        "story_versions",
        """
        status NOT IN (
            'approved',
            'rejected',
            'published',
            'withdrawn'
        )
        OR (
            reviewed_at IS NOT NULL
            AND review_notes IS NOT NULL
            AND length(trim(review_notes)) > 0
        )
        """,
    )

    # 6. Require publication timestamps.

    op.create_check_constraint(
        "check_story_version_publication",
        "story_versions",
        """
        status NOT IN ('published', 'withdrawn')
        OR published_at IS NOT NULL
        """,
    )

    # 7. Require withdrawal audit information.

    op.create_check_constraint(
        "check_story_version_withdrawal",
        "story_versions",
        """
        status != 'withdrawn'
        OR (
            withdrawn_at IS NOT NULL
            AND withdrawal_reason IS NOT NULL
            AND length(trim(withdrawal_reason)) > 0
        )
        """,
    )

    # 8. Permit only one published version for each
    # storybook, age band and language combination.

    op.create_index(
        "uq_published_story_version",
        "story_versions",
        [
            "storybook_id",
            "age_band",
            "language_code",
        ],
        unique=True,
        postgresql_where=sa.text(
            "status = 'published'"
        ),
    )


def downgrade() -> None:

    # 1. Remove the partial unique index.

    op.drop_index(
        "uq_published_story_version",
        table_name="story_versions",
    )

    # 2. Remove lifecycle check constraints.

    op.drop_constraint(
        "check_story_version_withdrawal",
        "story_versions",
        type_="check",
    )

    op.drop_constraint(
        "check_story_version_publication",
        "story_versions",
        type_="check",
    )

    op.drop_constraint(
        "check_story_version_review",
        "story_versions",
        type_="check",
    )

    op.drop_constraint(
        "check_story_version_submission",
        "story_versions",
        type_="check",
    )

    op.drop_constraint(
        "check_story_version_status",
        "story_versions",
        type_="check",
    )

    # 3. Remove named foreign keys.

    op.drop_constraint(
        "fk_story_version_withdrawn_by",
        "story_versions",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_story_version_published_by",
        "story_versions",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_story_version_reviewed_by",
        "story_versions",
        type_="foreignkey",
    )

    # 4. Remove added audit fields.

    op.drop_column(
        "story_versions",
        "withdrawal_reason",
    )

    op.drop_column(
        "story_versions",
        "withdrawn_at",
    )

    op.drop_column(
        "story_versions",
        "withdrawn_by",
    )

    op.drop_column(
        "story_versions",
        "published_at",
    )

    op.drop_column(
        "story_versions",
        "published_by",
    )

    op.drop_column(
        "story_versions",
        "review_notes",
    )

    op.drop_column(
        "story_versions",
        "reviewed_at",
    )

    op.drop_column(
        "story_versions",
        "reviewed_by",
    )

    op.drop_column(
        "story_versions",
        "submitted_at",
    )