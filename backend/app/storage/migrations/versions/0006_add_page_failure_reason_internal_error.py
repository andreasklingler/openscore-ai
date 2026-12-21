"""Add the page failure reason `internal_error`, for a page retry that met an unexpected error.

Revision ID: 0006
Revises: 0005

SQLite cannot change a check constraint in place, so the `pages.failure_reason` column is
recreated in a batch operation (a table copy) with the new list of allowed values. Values are
spelled out, as in 0001.
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"

PAGE_FAILURE_REASONS_BEFORE = (
    "refused",
    "invalid_output",
    "budget_exceeded",
    "provider_unavailable",
    "request_rejected",
    "output_truncated",
    "worker_crashed",
)
PAGE_FAILURE_REASONS_AFTER = (*PAGE_FAILURE_REASONS_BEFORE, "internal_error")
PAGE_FAILURE_REASON_CONSTRAINT_NAME = "pagefailurereason"


def _page_failure_reason_type(allowed_values: tuple[str, ...]) -> sa.Enum:
    """The column type of `pages.failure_reason` allowing exactly `allowed_values`."""
    return sa.Enum(
        *allowed_values,
        name=PAGE_FAILURE_REASON_CONSTRAINT_NAME,
        native_enum=False,
        create_constraint=True,
    )


def _change_allowed_page_failure_reasons(
    *, allowed_before: tuple[str, ...], allowed_after: tuple[str, ...]
) -> None:
    """Recreate `pages.failure_reason` so it allows exactly `allowed_after`."""
    with op.batch_alter_table(table_name="pages") as pages_table:
        pages_table.alter_column(
            column_name="failure_reason",
            existing_type=_page_failure_reason_type(allowed_values=allowed_before),
            type_=_page_failure_reason_type(allowed_values=allowed_after),
            existing_nullable=True,
        )


def upgrade() -> None:
    """Allow `internal_error` as the reason of a failed page."""
    _change_allowed_page_failure_reasons(
        allowed_before=PAGE_FAILURE_REASONS_BEFORE, allowed_after=PAGE_FAILURE_REASONS_AFTER
    )


class InternalErrorPagesExistError(RuntimeError):
    """Downgrading would lose why some pages failed, because the old schema can't say it."""


def downgrade() -> None:
    """Remove `internal_error` from the allowed page failure reasons.

    Refuses while a page failed with `internal_error`: the old schema has no value for it, and
    picking another reason would tell the user something false.
    """
    connection = op.get_bind()
    internal_error_page_count = connection.execute(
        sa.text("SELECT COUNT(*) FROM pages WHERE failure_reason = 'internal_error'")
    ).scalar_one()
    if internal_error_page_count > 0:
        message = f"{internal_error_page_count} pages failed with internal_error; retry them first"
        raise InternalErrorPagesExistError(message)
    _change_allowed_page_failure_reasons(
        allowed_before=PAGE_FAILURE_REASONS_AFTER, allowed_after=PAGE_FAILURE_REASONS_BEFORE
    )
