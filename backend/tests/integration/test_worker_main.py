import signal
import threading
from collections.abc import Iterator

import pytest

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    JobState,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.worker_main import (
    TERMINATION_SIGNALS,
    run_worker,
    stop_on_termination_signals,
)


@pytest.fixture
def restore_signal_handlers() -> Iterator[None]:
    original_handlers = {
        termination_signal: signal.getsignal(termination_signal)
        for termination_signal in TERMINATION_SIGNALS
    }
    yield
    for termination_signal, original_handler in original_handlers.items():
        signal.signal(termination_signal, original_handler)


def test_run_worker_recovers_interrupted_jobs_before_it_stops(app_settings: AppSettings) -> None:
    engine = create_database_engine(app_settings.database_url)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        repository = JobRepository(session=session)
        job = repository.create_job(NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64))
        repository.claim_oldest_uploaded_job()
        session.commit()
    stop_event = threading.Event()
    stop_event.set()

    run_worker(settings=app_settings, stop_event=stop_event)

    with session_factory() as session:
        recovered_job = JobRepository(session=session).get_job(job.id)
    engine.dispose()
    assert recovered_job.state is JobState.UPLOADED


@pytest.mark.usefixtures("restore_signal_handlers")
def test_sigterm_sets_the_stop_event() -> None:
    stop_event = threading.Event()
    stop_on_termination_signals(stop_event=stop_event)

    signal.raise_signal(signal.SIGTERM)

    assert stop_event.is_set()
