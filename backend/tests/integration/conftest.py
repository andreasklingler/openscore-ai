import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.core.config import (
    AppSettings,
)
from app.storage.engine.database import (
    upgrade_database_to_latest,
)
from tests.support.sample_pdfs import SAMPLE_PDF_DPI


@pytest.fixture
def app_settings(tmp_path: Path) -> AppSettings:
    # A fresh, migrated SQLite file and data directory per test; small limits keep tests fast.
    database_path = tmp_path / "app.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    upgrade_database_to_latest(database_url)
    return AppSettings(
        database_url=database_url,
        data_directory=tmp_path / "data",
        page_render_dpi=SAMPLE_PDF_DPI,
        max_upload_bytes=200_000,
        max_upload_pages=3,
        worker_poll_interval_seconds=0.01,
    )


@pytest.fixture
def event_loop_runner() -> Iterator[asyncio.Runner]:
    # The worker runs its async page reading on one event loop for its whole life.
    with asyncio.Runner() as runner:
        yield runner
