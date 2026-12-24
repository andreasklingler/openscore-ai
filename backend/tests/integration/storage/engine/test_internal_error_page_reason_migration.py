from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from app.storage.engine.database import (
    MIGRATIONS_DIRECTORY,
    create_database_engine,
)

REVISION_BEFORE_INTERNAL_ERROR = "0005"
REVISION_WITH_INTERNAL_ERROR = "0006"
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


def insert_job_with_one_failed_page(engine: Engine) -> None:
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
                "INSERT INTO pages (job_id, page_number, image_sha256, status, failure_reason)"
                " VALUES (:job_id, 1, :image_hash, 'failed', 'worker_crashed')"
            ),
            {"job_id": JOB_ID, "image_hash": "b" * 64},
        )


def fail_the_page_with_internal_error(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("UPDATE pages SET failure_reason = 'internal_error'"))


def test_before_the_upgrade_internal_error_is_refused(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
    insert_job_with_one_failed_page(engine)

    with pytest.raises(IntegrityError):
        fail_the_page_with_internal_error(engine)


def test_upgrade_allows_internal_error_and_keeps_the_rows(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
    insert_job_with_one_failed_page(engine)

    command.upgrade(config=alembic_config, revision=REVISION_WITH_INTERNAL_ERROR)
    fail_the_page_with_internal_error(engine)

    with engine.connect() as connection:
        failure_reason = connection.execute(text("SELECT failure_reason FROM pages")).scalar_one()
    assert failure_reason == "internal_error"


def test_after_the_upgrade_an_unknown_reason_is_still_refused(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
    insert_job_with_one_failed_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_INTERNAL_ERROR)

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE pages SET failure_reason = 'unknown_reason'"))


def test_downgrade_keeps_pages_with_older_reasons(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
    insert_job_with_one_failed_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_INTERNAL_ERROR)

    command.downgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)

    with engine.connect() as connection:
        failure_reason = connection.execute(text("SELECT failure_reason FROM pages")).scalar_one()
    assert failure_reason == "worker_crashed"


def test_downgrade_refuses_while_a_page_failed_with_internal_error(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
    insert_job_with_one_failed_page(engine)
    command.upgrade(config=alembic_config, revision=REVISION_WITH_INTERNAL_ERROR)
    fail_the_page_with_internal_error(engine)

    with pytest.raises(RuntimeError, match="internal_error"):
        command.downgrade(config=alembic_config, revision=REVISION_BEFORE_INTERNAL_ERROR)
