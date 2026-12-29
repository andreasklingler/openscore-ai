"""Migration 0023: `part_sheets.merged_version` and the score version cause `scan`."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from tests.integration.storage.engine.test_job_survey_migration import (
    alembic_config,
    engine,
    insert_job_with_one_page,
)

__all__ = ["alembic_config", "engine"]

REVISION_BEFORE_SCANS = "0022"
REVISION_WITH_SCANS = "0023"


def test_downgrade_clears_the_cause_of_versions_a_scan_made(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_WITH_SCANS)
    insert_job_with_one_page(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO score_versions (job_id, version, score_format_version, "
                "stored_score_json, created_at, cause) "
                "SELECT id, 1, 1, '{}', '2026-01-01 00:00:00', 'scan' FROM jobs"
            )
        )

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_SCANS)

    with engine.connect() as connection:
        cause = connection.execute(text("SELECT cause FROM score_versions")).scalar_one()
    columns = [column["name"] for column in inspect(engine).get_columns("part_sheets")]
    assert cause is None
    assert "merged_version" not in columns
