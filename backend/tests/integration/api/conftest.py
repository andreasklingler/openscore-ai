from collections.abc import Iterator

import pytest

from app.core.config import (
    AppSettings,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.engine.file_store import (
    FileStore,
)
from tests.integration.api.stored_jobs import StoredJobs


@pytest.fixture
def stored_jobs(app_settings: AppSettings) -> Iterator[StoredJobs]:
    engine = create_database_engine(app_settings.database_url)
    yield StoredJobs(
        session_factory=create_session_factory(engine),
        file_store=FileStore(data_directory=app_settings.data_directory),
    )
    engine.dispose()
