"""Add the job state `awaiting_choice`, the upload flag and the `reading_choices` table.

Revision ID: 0015
Revises: 0014

As in 0014, `jobs.state` is recreated in a batch operation with the new list of allowed values.
Jobs uploaded before this revision did not ask to check their parts first.
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"

JOB_STATES_BEFORE = (
    "uploaded",
    "preparing",
    "surveying",
    "transcribing",
    "ready_for_review",
    "retrying_page",
    "reviewed",
    "failed",
)
JOB_STATES_AFTER = (*JOB_STATES_BEFORE, "awaiting_choice")
JOB_STATE_CONSTRAINT_NAME = "jobstate"


def _job_state_type(allowed_values: tuple[str, ...]) -> sa.Enum:
    """The column type of `jobs.state` allowing exactly `allowed_values`."""
    return sa.Enum(
        *allowed_values,
        name=JOB_STATE_CONSTRAINT_NAME,
        native_enum=False,
        create_constraint=True,
    )


def upgrade() -> None:
    """Allow `awaiting_choice`, add `jobs.check_parts_first` and the choices table."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            type_=_job_state_type(allowed_values=JOB_STATES_AFTER),
            existing_nullable=False,
        )
        jobs_table.add_column(
            sa.Column("check_parts_first", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.create_table(
        "reading_choices",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("stored_choice_json", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    """Put waiting jobs back to `uploaded`, then remove the table, the column and the state."""
    op.execute(sa.text("UPDATE jobs SET state = 'uploaded' WHERE state = 'awaiting_choice'"))
    op.drop_table("reading_choices")
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.drop_column(column_name="check_parts_first")
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_AFTER),
            type_=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            existing_nullable=False,
        )
