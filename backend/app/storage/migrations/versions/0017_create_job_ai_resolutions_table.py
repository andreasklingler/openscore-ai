"""Create the `job_ai_resolutions` table for what the AI settles of a job's review.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    """Add the table; existing jobs have no row, so nothing changes for them."""
    op.create_table(
        "job_ai_resolutions",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("resolutions_json", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    """Drop the table."""
    op.drop_table("job_ai_resolutions")
