
"""add knowledge fact reviewer audit field

Revision ID: b6de5ecfff5c
Revises: a637308fab89
Create Date: 2026-12-28 22:18:19.712114

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b6de5ecfff5c"

down_revision: Union[str, Sequence[str], None] = (
    "a637308fab89"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.add_column(
        "knowledge_facts",
        sa.Column(
            "reviewed_by",
            sa.Uuid(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_knowledge_facts_reviewed_by",
        "knowledge_facts",
        "parents",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        "fk_knowledge_facts_reviewed_by",
        "knowledge_facts",
        type_="foreignkey",
    )

    op.drop_column(
        "knowledge_facts",
        "reviewed_by",
    )
