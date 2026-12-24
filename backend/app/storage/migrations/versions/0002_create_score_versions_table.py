"""Create the score_versions table.

Revision ID: 0002
Revises: 0001

Column types are spelled out instead of imported from `app.storage.engine.tables`, as in 0001.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    """Create `score_versions`, one row per job and version."""
    op.create_table(
        "score_versions",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("score_format_version", sa.Integer(), nullable=False),
        sa.Column("stored_score_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.PrimaryKeyConstraint("job_id", "version"),
    )


def downgrade() -> None:
    """Drop `score_versions`."""
    op.drop_table(table_name="score_versions")
