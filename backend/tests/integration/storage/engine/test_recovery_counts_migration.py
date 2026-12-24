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

REVISION_BEFORE_RECOVERY_COUNTS = "0003"
REVISION_WITH_RECOVERY_COUNTS = "0004"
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
    """Insert a job and its page the way the schema before the recovery counts stored them."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO jobs (id, upload_file_name, pdf_sha256, state, page_count,"
                " tokens_used, created_at, updated_at) VALUES (:id, 'etude.pdf', :pdf_hash,"
                " 'ready_for_review', 1, 0, '2026-12-20 17:00:00', '2026-12-20 17:00:00')"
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


def fail_the_page_with_worker_crashed(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE pages SET status = 'failed', failure_reason = 'worker_crashed'")
        )


def test_upgrade_starts_existing_jobs_and_pages_without_recoveries(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_RECOVERY_COUNTS)
    insert_job_with_one_page(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_RECOVERY_COUNTS)

    with engine.connect() as connection:
        recovery_count = connection.execute(text("SELECT recovery_count FROM jobs")).scalar_one()
        retry_recovery_count = connection.execute(
            text("SELECT retry_recovery_count FROM pages")
        ).scalar_one()
    assert recovery_count == 0
    assert retry_recovery_count == 0


def test_downgrade_removes_the_counts_and_keeps_the_rows(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_RECOVERY_COUNTS)
    insert_job_with_one_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_RECOVERY_COUNTS)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_RECOVERY_COUNTS)

    with engine.connect() as connection:
        page_status = connection.execute(text("SELECT status FROM pages")).scalar_one()
        job_columns = connection.execute(text("SELECT name FROM pragma_table_info('jobs')"))
        job_column_names = list(job_columns.scalars())
    assert page_status == "ok"
    assert "recovery_count" not in job_column_names


def test_downgrade_refuses_while_a_page_failed_with_worker_crashed(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_RECOVERY_COUNTS)
    insert_job_with_one_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_RECOVERY_COUNTS)
    fail_the_page_with_worker_crashed(engine)

    with pytest.raises(RuntimeError, match="worker_crashed"):
        command.downgrade(config=alembic_config, revision=REVISION_BEFORE_RECOVERY_COUNTS)
