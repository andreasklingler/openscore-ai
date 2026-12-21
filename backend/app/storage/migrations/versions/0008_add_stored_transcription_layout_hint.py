"""Add the hash of the layout hint to the stored transcriptions.

Revision ID: 0008
Revises: 0007

Existing rows were read without a layout in the prompt, so the new column starts as NULL for
them and their cache key text stays as it is.
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"

SHA256_HEX_LENGTH = 64


def upgrade() -> None:
    """Add the nullable `stored_transcriptions.layout_hint_sha256` column."""
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.add_column(
            sa.Column("layout_hint_sha256", sa.String(length=SHA256_HEX_LENGTH), nullable=True)
        )


def downgrade() -> None:
    """Remove `stored_transcriptions.layout_hint_sha256`.

    Rows read with a layout hint keep their cache key text, which names the hint's hash, so they
    are still found only by a call with the same hint.
    """
    with op.batch_alter_table(table_name="stored_transcriptions") as stored_transcriptions_table:
        stored_transcriptions_table.drop_column(column_name="layout_hint_sha256")
