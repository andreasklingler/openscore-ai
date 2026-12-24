"""Migration 0015: `awaiting_choice`, `jobs.check_parts_first` and `reading_choices`."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from tests.integration.storage.engine.test_job_survey_migration import (
    alembic_config,
    engine,
    insert_job_with_one_page,
)

__all__ = ["alembic_config", "engine"]

REVISION_BEFORE_CHOICE = "0014"
REVISION_WITH_CHOICE = "0015"


def test_upgrade_keeps_jobs_and_allows_waiting(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_CHOICE)
    insert_job_with_one_page(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_CHOICE)
    with engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'awaiting_choice'"))

    with engine.connect() as connection:
        row = connection.execute(text("SELECT state, check_parts_first FROM jobs")).one()
    assert tuple(row) == ("awaiting_choice", 0)


def test_downgrade_returns_waiting_jobs_to_uploaded(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_CHOICE)
    insert_job_with_one_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_CHOICE)
    with engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'awaiting_choice'"))

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_CHOICE)

    with engine.connect() as connection:
        state = connection.execute(text("SELECT state FROM jobs")).scalar_one()
    assert state == "uploaded"
