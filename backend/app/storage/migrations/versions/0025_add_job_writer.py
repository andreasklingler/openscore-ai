"""Add `jobs.writer` and `jobs.checks_writer_habits`.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"


def upgrade() -> None:
    """Add the columns."""
    op.add_column("jobs", sa.Column("writer", sa.String(100), nullable=True))
    op.add_column(
        "jobs",
        sa.Column("checks_writer_habits", sa.Boolean, nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    """Drop the columns."""
    op.drop_column("jobs", "checks_writer_habits")
    op.drop_column("jobs", "writer")
