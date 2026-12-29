"""Add `jobs.coloured_note_count`, shown on the piece's card without checking its score.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    """Add the column; NULL until the job's score is checked."""
    with op.batch_alter_table("jobs") as batch_operations:
        batch_operations.add_column(sa.Column("coloured_note_count", sa.Integer, nullable=True))


def downgrade() -> None:
    """Drop the column."""
    with op.batch_alter_table("jobs") as batch_operations:
        batch_operations.drop_column("coloured_note_count")
