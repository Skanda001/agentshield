"""Temporary connector state with credential-scoped keys."""

import sqlalchemy as sa
from alembic import op

revision = "b3fc7d301e20"
down_revision = "a9b8c7d6e5f4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "playground_state",
        sa.Column("slot", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_playground_expires", "playground_state", ["expires"])


def downgrade():
    op.drop_table("playground_state")
