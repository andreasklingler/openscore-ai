"""Add `score_versions.cause`: why a version was saved, for the history.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    """Add the column; NULL for existing versions, whose cause the decisions tell."""
    cause = sa.Enum(
        "user",
        "undo",
        "page_retry",
        name="scorechangecause",
        native_enum=False,
        create_constraint=True,
    )
    with op.batch_alter_table("score_versions") as batch_operations:
        batch_operations.add_column(sa.Column("cause", cause, nullable=True))


def downgrade() -> None:
    """Drop the column."""
    with op.batch_alter_table("score_versions") as batch_operations:
        batch_operations.drop_column("cause")
