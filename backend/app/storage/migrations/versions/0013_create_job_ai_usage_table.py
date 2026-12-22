"""Create the table of the tokens each job used per model.

Revision ID: 0013
Revises: 0012

Jobs read before this revision have no rows; only their total in `jobs.tokens_used` is known.
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    """Create `job_ai_usage`, one row per job and model."""
    op.create_table(
        "job_ai_usage",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("model", sa.String(length=200), primary_key=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    """Drop `job_ai_usage`; `jobs.tokens_used` keeps the totals."""
    op.drop_table(table_name="job_ai_usage")
