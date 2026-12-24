"""Create the review_decisions table.

Revision ID: 0005
Revises: 0004

Column types and enum values are spelled out instead of imported from `app.storage.engine.tables`,
as in 0001.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"

DECISION_KINDS = ("accept", "keep")


def upgrade() -> None:
    """Create `review_decisions`, one row per decision, numbered per job."""
    op.create_table(
        "review_decisions",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("decision_number", sa.Integer(), nullable=False),
        sa.Column("issue_id", sa.Text(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                *DECISION_KINDS, name="decisionkind", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("seen_score_version", sa.Integer(), nullable=False),
        sa.Column("produced_score_version", sa.Integer(), nullable=True),
        sa.Column("accepted_edits_json", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.PrimaryKeyConstraint("job_id", "decision_number"),
        sa.UniqueConstraint("job_id", "issue_id"),
    )


def downgrade() -> None:
    """Drop `review_decisions`."""
    op.drop_table(table_name="review_decisions")
