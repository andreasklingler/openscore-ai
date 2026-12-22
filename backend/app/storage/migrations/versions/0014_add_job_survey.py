"""Add the job state `surveying` and the link from a job to its stored survey.

Revision ID: 0014
Revises: 0013

SQLite cannot change a check constraint in place, so the `jobs.state` column is recreated in a
batch operation (a table copy) with the new list of allowed values. Values are spelled out, as
in 0001. Jobs read before this revision have no survey, so `survey_key` starts as NULL.
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"

JOB_STATES_BEFORE = (
    "uploaded",
    "preparing",
    "transcribing",
    "ready_for_review",
    "retrying_page",
    "reviewed",
    "failed",
)
JOB_STATES_AFTER = (*JOB_STATES_BEFORE, "surveying")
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
    """Allow `surveying` and add the nullable `jobs.survey_key` column."""
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            type_=_job_state_type(allowed_values=JOB_STATES_AFTER),
            existing_nullable=False,
        )
        jobs_table.add_column(sa.Column("survey_key", sa.Text(), nullable=True))


def downgrade() -> None:
    """Put surveying jobs back to `uploaded`, then remove the state and the column."""
    op.execute(sa.text("UPDATE jobs SET state = 'uploaded' WHERE state = 'surveying'"))
    with op.batch_alter_table(table_name="jobs") as jobs_table:
        jobs_table.drop_column(column_name="survey_key")
        jobs_table.alter_column(
            column_name="state",
            existing_type=_job_state_type(allowed_values=JOB_STATES_AFTER),
            type_=_job_state_type(allowed_values=JOB_STATES_BEFORE),
            existing_nullable=False,
        )
