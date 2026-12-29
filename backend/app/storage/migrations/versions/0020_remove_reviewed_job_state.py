"""Remove the job state `reviewed`: a piece is never finished.

Revision ID: 0020
Revises: 0019

Finished jobs go back to `ready_for_review`, so they can be changed again. As in 0015,
`jobs.state` is recreated in a batch operation with the new list of allowed values.
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"

JOB_STATES_AFTER = (
    "uploaded",
    "preparing",
    "surveying",
    "awaiting_choice",
    "transcribing",
    "ready_for_review",
    "retrying_page",
    "failed",
)
JOB_STATES_BEFORE = (*JOB_STATES_AFTER, "reviewed")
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
    """Reopen finished jobs, then stop allowing `reviewed`."""
    op.execute(sa.text("UPDATE jobs SET state = 'ready_for_review' WHERE state = 'reviewed'"))
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            type_=_job_state_type(allowed_values=JOB_STATES_AFTER),
            existing_nullable=False,
        )


def downgrade() -> None:
    """Allow `reviewed` again; the reopened jobs stay open."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_AFTER),
            type_=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            existing_nullable=False,
        )
