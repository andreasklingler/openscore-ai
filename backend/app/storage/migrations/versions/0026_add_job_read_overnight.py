"""Add `jobs.read_overnight` and `jobs.overnight_recovery_count`.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade() -> None:
    """Add the columns."""
    op.add_column(
        "jobs",
        sa.Column("read_overnight", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "jobs",
        sa.Column("overnight_recovery_count", sa.Integer, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    """Drop the columns."""
    op.drop_column("jobs", "overnight_recovery_count")
    op.drop_column("jobs", "read_overnight")
