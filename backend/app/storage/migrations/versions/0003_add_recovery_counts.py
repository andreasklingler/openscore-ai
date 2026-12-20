"""Add the crash recovery counts and the page failure reason `worker_crashed`.

Revision ID: 0003
Revises: 0002

Both counts start at 0 for existing rows. SQLite cannot change a check constraint in place, so
the `pages.failure_reason` column is recreated in a batch operation (a table copy) with the new
list of allowed values. Values are spelled out, as in 0001.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

PAGE_FAILURE_REASONS_BEFORE = (
    "refused",
    "invalid_output",
    "budget_exceeded",
    "provider_unavailable",
    "request_rejected",
    "output_truncated",
)
PAGE_FAILURE_REASONS_AFTER = (*PAGE_FAILURE_REASONS_BEFORE, "worker_crashed")
PAGE_FAILURE_REASON_CONSTRAINT_NAME = "pagefailurereason"


def _page_failure_reason_type(allowed_values: tuple[str, ...]) -> sa.Enum:
    """The column type of `pages.failure_reason` allowing exactly `allowed_values`."""
    return sa.Enum(
        *allowed_values,
        name=PAGE_FAILURE_REASON_CONSTRAINT_NAME,
        native_enum=False,
        create_constraint=True,
    )


def upgrade() -> None:
    """Add `jobs.recovery_count` and `pages.retry_recovery_count`, allow `worker_crashed`."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.add_column(
            sa.Column("recovery_count", sa.Integer(), server_default=sa.text("0"), nullable=False)
        )
    with op.batch_alter_table(table_name="pages") as pages_table:
        pages_table.add_column(
            sa.Column(
                "retry_recovery_count", sa.Integer(), server_default=sa.text("0"), nullable=False
            )
        )
        pages_table.alter_column(
            column_name="failure_reason",
            existing_type=_page_failure_reason_type(allowed_values=PAGE_FAILURE_REASONS_BEFORE),
            type_=_page_failure_reason_type(allowed_values=PAGE_FAILURE_REASONS_AFTER),
            existing_nullable=True,
        )


class WorkerCrashedPagesExistError(RuntimeError):
    """Downgrading would lose why some pages failed, because the old schema can't say it."""


def downgrade() -> None:
    """Remove both counts and `worker_crashed`.

    Refuses while a page failed with `worker_crashed`: the old schema has no value for it, and
    picking another reason would tell the user something false.
    """
    connection = op.get_bind()
    worker_crashed_page_count = connection.execute(
        sa.text("SELECT COUNT(*) FROM pages WHERE failure_reason = 'worker_crashed'")
    ).scalar_one()
    if worker_crashed_page_count > 0:
        message = f"{worker_crashed_page_count} pages failed with worker_crashed; retry them first"
        raise WorkerCrashedPagesExistError(message)
    with op.batch_alter_table(table_name="pages") as pages_table:
        pages_table.alter_column(
            column_name="failure_reason",
            existing_type=_page_failure_reason_type(allowed_values=PAGE_FAILURE_REASONS_AFTER),
            type_=_page_failure_reason_type(allowed_values=PAGE_FAILURE_REASONS_BEFORE),
            existing_nullable=True,
        )
        pages_table.drop_column(column_name="retry_recovery_count")
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.drop_column(column_name="recovery_count")
