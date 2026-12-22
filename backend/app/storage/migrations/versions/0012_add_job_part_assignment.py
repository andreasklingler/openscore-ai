"""Add the part assignment to the jobs.

Revision ID: 0012
Revises: 0011

Jobs read before this revision have no stored assignment, so the new column starts as NULL for
them.
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    """Add the nullable `jobs.part_assignment_json` column."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.add_column(sa.Column("part_assignment_json", sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove `jobs.part_assignment_json`; the jobs themselves stay."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.drop_column(column_name="part_assignment_json")
