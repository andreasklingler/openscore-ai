"""Migration 0014: the `surveying` job state and `jobs.survey_key`."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from app.storage.engine.database import (
    MIGRATIONS_DIRECTORY,
    create_database_engine,
)

REVISION_BEFORE_SURVEY = "0013"
REVISION_WITH_SURVEY = "0014"
JOB_ID = "00000000000040008000000000000001"


@pytest.fixture
def alembic_config(tmp_path: Path) -> Config:
    database_path = tmp_path / "migration.db"
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


@pytest.fixture
def engine(alembic_config: Config) -> Iterator[Engine]:
    database_url = alembic_config.get_main_option("sqlalchemy.url")
    assert database_url is not None
    engine = create_database_engine(database_url)
    yield engine
    engine.dispose()


def insert_job_with_one_page(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO jobs (id, upload_file_name, pdf_sha256, state, page_count,"
                " tokens_used, created_at, updated_at) VALUES (:id, 'etude.pdf', :pdf_hash,"
                " 'ready_for_review', 1, 0, '2026-12-22 14:00:00', '2026-12-22 14:00:00')"
            ),
            {"id": JOB_ID, "pdf_hash": "a" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO pages (job_id, page_number, image_sha256, status)"
                " VALUES (:job_id, 1, :image_hash, 'ok')"
            ),
            {"job_id": JOB_ID, "image_hash": "b" * 64},
        )


def test_upgrade_keeps_jobs_and_pages_and_allows_surveying(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_SURVEY)
    insert_job_with_one_page(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_SURVEY)
    with engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'surveying'"))

    with engine.connect() as connection:
        job_row = connection.execute(text("SELECT state, survey_key FROM jobs")).one()
        page_count = connection.execute(text("SELECT COUNT(*) FROM pages")).scalar_one()
    assert tuple(job_row) == ("surveying", None)
    assert page_count == 1


def test_downgrade_returns_surveying_jobs_to_uploaded(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_SURVEY)
    insert_job_with_one_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_SURVEY)
    with engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'surveying'"))

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_SURVEY)

    with engine.connect() as connection:
        state = connection.execute(text("SELECT state FROM jobs")).scalar_one()
    assert state == "uploaded"
