"""Add the tables for what the user writes about a piece in the library.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade() -> None:
    """A job without rows shows what its score says and has no tags."""
    op.create_table(
        "piece_labels",
        sa.Column("job_id", sa.Uuid, sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("title", sa.Text, nullable=True),
        sa.Column("composer", sa.Text, nullable=True),
        sa.Column("first_words", sa.Text, nullable=True),
    )
    op.create_table(
        "piece_tags",
        sa.Column("job_id", sa.Uuid, sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("tag", sa.Text, nullable=False),
    )


def downgrade() -> None:
    """Drop both tables."""
    op.drop_table("piece_tags")
    op.drop_table("piece_labels")
