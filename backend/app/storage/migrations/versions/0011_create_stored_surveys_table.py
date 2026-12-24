"""Create the stored_surveys table.

Revision ID: 0011
Revises: 0010

Column types are spelled out instead of imported from `app.storage.engine.tables`, as in 0001.
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    """Create `stored_surveys`, one row per survey key."""
    op.create_table(
        "stored_surveys",
        sa.Column("survey_key", sa.Text(), nullable=False),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("prompt_version", sa.String(length=200), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("reasoning_effort", sa.String(length=20), nullable=True),
        sa.Column("output_json", sa.Text(), nullable=False),
        sa.Column("called_at", sa.DateTime(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("call_duration_seconds", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("survey_key"),
    )


def downgrade() -> None:
    """Drop `stored_surveys`."""
    op.drop_table(table_name="stored_surveys")
