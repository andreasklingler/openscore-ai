"""Add `part_sheets.check_state`: the AI's check of a matched sheet that is still to be done.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    """Add the column; NULL for existing sheets, so none of them is checked unasked."""
    check_state = sa.Enum(
        "waiting",
        "checking",
        name="partsheetcheckstate",
        native_enum=False,
        create_constraint=True,
    )
    with op.batch_alter_table("part_sheets") as batch_operations:
        batch_operations.add_column(sa.Column("check_state", check_state, nullable=True))


def downgrade() -> None:
    """Drop the column."""
    with op.batch_alter_table("part_sheets") as batch_operations:
        batch_operations.drop_column("check_state")
