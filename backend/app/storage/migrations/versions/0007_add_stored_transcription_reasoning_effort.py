"""Add the reasoning effort to the stored transcriptions.

Revision ID: 0007
Revises: 0006

Existing rows were read without a reasoning effort in the call, so the new column starts as
NULL for them and their cache key text stays as it is.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"

REASONING_EFFORT_MAX_LENGTH = 20


def upgrade() -> None:
    """Add the nullable `stored_transcriptions.reasoning_effort` column."""
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.add_column(
            sa.Column(
                "reasoning_effort", sa.String(length=REASONING_EFFORT_MAX_LENGTH), nullable=True
            )
        )


def downgrade() -> None:
    """Remove `stored_transcriptions.reasoning_effort`.

    Rows read with an effort keep their cache key text, which names the effort, so they are
    still found only by a call with the same effort.
    """
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.drop_column(column_name="reasoning_effort")
