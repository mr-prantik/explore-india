"""add storybook approval content fingerprint

Revision ID: fbf5c9ead7a3
Revises: 48225449e105
Create Date: 2026-12-29 18:18:03.063972

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fbf5c9ead7a3'
down_revision: Union[str, Sequence[str], None] = '48225449e105'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.add_column(
        "story_versions",
        sa.Column(
            "approved_content_fingerprint",
            sa.String(length=64),
            nullable=True,
        ),
    )


def downgrade() -> None:

    op.drop_column(
        "story_versions",
        "approved_content_fingerprint",
    )
