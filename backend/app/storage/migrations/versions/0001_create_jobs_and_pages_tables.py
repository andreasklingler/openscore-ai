"""Create the jobs and pages tables.

Revision ID: 0001
Revises: none

Migrations spell out column types and enum values instead of importing them from
`app.storage.engine.tables`, so later changes to the table models cannot change an old migration.
Timestamps are plain `DateTime` here; `UtcDateTime` only converts in Python and stores the same.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None

JOB_STATES = (
    "uploaded",
    "preparing",
    "transcribing",
    "ready_for_review",
    "retrying_page",
    "reviewed",
    "failed",
)
JOB_FAILURE_REASONS = ("pdf_unreadable", "all_pages_failed", "no_music_found", "internal_error")
PAGE_STATUSES = ("pending", "reading", "ok", "failed", "retry_queued")
PAGE_FAILURE_REASONS = (
    "refused",
    "invalid_output",
    "budget_exceeded",
    "provider_unavailable",
    "request_rejected",
    "output_truncated",
)


def upgrade() -> None:
    """Create `jobs` and `pages`, and the index for listing jobs newest first."""
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("upload_file_name", sa.String(length=255), nullable=False),
        sa.Column("pdf_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "state",
            sa.Enum(*JOB_STATES, name="jobstate", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column(
            "failure_reason",
            sa.Enum(
                *JOB_FAILURE_REASONS,
                name="jobfailurereason",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(index_name="ix_jobs_created_at", table_name="jobs", columns=["created_at"])
    op.create_table(
        "pages",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*PAGE_STATUSES, name="pagestatus", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column(
            "failure_reason",
            sa.Enum(
                *PAGE_FAILURE_REASONS,
                name="pagefailurereason",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.PrimaryKeyConstraint("job_id", "page_number"),
    )


def downgrade() -> None:
    """Drop `pages` and `jobs`."""
    op.drop_table(table_name="pages")
    op.drop_index(index_name="ix_jobs_created_at", table_name="jobs")
    op.drop_table(table_name="jobs")
