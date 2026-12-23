"""Create the `part_sheets` and `part_sheet_pages` tables for further PDFs of a job.

Revision ID: 0016
Revises: 0015

Existing jobs keep their PDF in `jobs` as source 1 and have no part sheets.
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"

PART_SHEET_STATES = ("uploaded", "reading", "read", "failed")
FAILURE_REASONS = ("pdf_unreadable", "all_pages_failed", "no_music_found", "internal_error")


def upgrade() -> None:
    """Add `jobs.last_source_number` and the two part sheet tables."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.add_column(
            sa.Column("last_source_number", sa.Integer(), nullable=False, server_default="1")
        )
    op.create_table(
        "part_sheets",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("source_number", sa.Integer(), primary_key=True),
        sa.Column("upload_file_name", sa.String(length=255), nullable=False),
        sa.Column("pdf_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                *PART_SHEET_STATES,
                name="partsheetstate",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "failure_reason",
            sa.Enum(
                *FAILURE_REASONS,
                name="jobfailurereason",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("matched_part_id", sa.Text(), nullable=True),
        sa.Column("recovery_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stored_score_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "part_sheet_pages",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("source_number", sa.Integer(), primary_key=True),
        sa.Column("page_number", sa.Integer(), primary_key=True),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id", "source_number"], ["part_sheets.job_id", "part_sheets.source_number"]
        ),
    )


def downgrade() -> None:
    """Remove the part sheets; the jobs and their scores stay."""
    op.drop_table("part_sheet_pages")
    op.drop_table("part_sheets")
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.drop_column(column_name="last_source_number")
