from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
    upgrade_database_to_latest,
)


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    # A fresh SQLite file per test, migrated the same way the app migrates it.
    database_path = tmp_path / "test.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    upgrade_database_to_latest(database_url)
    return database_url


@pytest.fixture
def session(database_url: str) -> Iterator[Session]:
    engine = create_database_engine(database_url)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        yield session
    engine.dispose()
