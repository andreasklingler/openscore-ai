"""Add the page layout to the pages.

Revision ID: 0010
Revises: 0009

Pages prepared before this revision have no stored layout, so the new column starts as NULL for
them.
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    """Add the nullable `pages.page_layout_json` column."""
    with op.batch_alter_table(table_name="pages") as pages_table:
        pages_table.add_column(sa.Column("page_layout_json", sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove `pages.page_layout_json`; the pages themselves stay."""
    with op.batch_alter_table(table_name="pages") as pages_table:
        pages_table.drop_column(column_name="page_layout_json")
