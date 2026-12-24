"""Migration 0016: the part sheet tables and `jobs.last_source_number`."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from tests.integration.storage.engine.test_job_survey_migration import (
    alembic_config,
    engine,
    insert_job_with_one_page,
)

__all__ = ["alembic_config", "engine"]

REVISION_BEFORE_PART_SHEETS = "0015"
REVISION_WITH_PART_SHEETS = "0016"


def test_upgrade_keeps_jobs_with_their_pdf_as_the_only_source(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_PART_SHEETS)
    insert_job_with_one_page(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_PART_SHEETS)

    with engine.connect() as connection:
        last_source = connection.execute(text("SELECT last_source_number FROM jobs")).scalar_one()
        sheet_count = connection.execute(text("SELECT COUNT(*) FROM part_sheets")).scalar_one()
    assert (last_source, sheet_count) == (1, 0)


def test_downgrade_removes_part_sheets_and_keeps_jobs(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_WITH_PART_SHEETS)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_PART_SHEETS)

    table_names = inspect(engine).get_table_names()
    assert "jobs" in table_names
    assert "part_sheets" not in table_names
