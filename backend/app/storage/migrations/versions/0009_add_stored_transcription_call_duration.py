"""Add the duration of the AI call to the stored transcriptions.

Revision ID: 0009
Revises: 0008

Answers stored before this revision were not timed, so the new column starts as NULL for them.
The duration is not part of the cache key, so every stored answer is still found.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    """Add the nullable `stored_transcriptions.call_duration_seconds` column."""
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.add_column(
            sa.Column("call_duration_seconds", sa.Float(), nullable=True)
        )


def downgrade() -> None:
    """Remove `stored_transcriptions.call_duration_seconds`; the answers themselves stay."""
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.drop_column(column_name="call_duration_seconds")
