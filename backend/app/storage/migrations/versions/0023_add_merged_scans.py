"""Add `part_sheets.merged_version` and the score version cause `scan`.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"

CAUSES_BEFORE = ("user", "undo", "page_retry")
CAUSES_AFTER = (*CAUSES_BEFORE, "scan")


def _cause_type(allowed_values: tuple[str, ...]) -> sa.Enum:
    """The column type of `score_versions.cause` allowing exactly `allowed_values`."""
    return sa.Enum(
        *allowed_values, name="scorechangecause", native_enum=False, create_constraint=True
    )


def upgrade() -> None:
    """Allow the new cause; NULL `merged_version` means the scan is not part of the score."""
    with op.batch_alter_table("score_versions") as score_versions_table:
        score_versions_table.alter_column(
            column_name="cause",
            existing_type=_cause_type(CAUSES_BEFORE),
            type_=_cause_type(CAUSES_AFTER),
            existing_nullable=True,
        )
    with op.batch_alter_table("part_sheets") as part_sheets_table:
        part_sheets_table.add_column(sa.Column("merged_version", sa.Integer, nullable=True))


def downgrade() -> None:
    """Drop the column; versions made by a scan lose their cause."""
    op.execute("UPDATE score_versions SET cause = NULL WHERE cause = 'scan'")
    with op.batch_alter_table("part_sheets") as part_sheets_table:
        part_sheets_table.drop_column("merged_version")
    with op.batch_alter_table("score_versions") as score_versions_table:
        score_versions_table.alter_column(
            column_name="cause",
            existing_type=_cause_type(CAUSES_AFTER),
            type_=_cause_type(CAUSES_BEFORE),
            existing_nullable=True,
        )
