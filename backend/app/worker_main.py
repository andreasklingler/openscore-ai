"""Entry point of the job worker process: `python -m app.worker_main` from `backend/`.

Reads the settings, configures logging, recovers jobs a crash left behind and runs jobs
until the process gets SIGTERM or SIGINT (Ctrl+C). The database must be migrated first
(`alembic upgrade head`).
"""

import asyncio
import logging
import signal
import threading
from types import FrameType

from app.core.config import (
    AppSettings,
    load_settings,
)
from app.core.logging_setup import (
    configure_logging,
)
from app.llm.providers.unconfigured_client import (
    create_llm_client_or_stand_in,
)
from app.services.worker.worker import (
    JobWorker,
    WorkerDependencies,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.engine.file_store import (
    FileStore,
)

logger = logging.getLogger(__name__)

TERMINATION_SIGNALS = (signal.SIGTERM, signal.SIGINT)


def run_worker(*, settings: AppSettings, stop_event: threading.Event) -> None:
    """Recover interrupted jobs, then run jobs until `stop_event` is set."""
    engine = create_database_engine(settings.database_url)
    # One event loop for the worker's whole life: the OpenAI SDK's connection pool is bound to
    # the loop it was first used on, so a new loop per job (asyncio.run) would break it.
    with asyncio.Runner() as event_loop_runner:
        dependencies = WorkerDependencies(
            session_factory=create_session_factory(engine),
            file_store=FileStore(data_directory=settings.data_directory),
            settings=settings,
            llm_client=create_llm_client_or_stand_in(settings=settings),
            event_loop_runner=event_loop_runner,
        )
        worker = JobWorker(dependencies=dependencies)
        logger.info("Worker started")
        worker.recover_interrupted_jobs()
        worker.run_until_stopped(stop_event=stop_event)
    engine.dispose()
    logger.info("Worker stopped")


def stop_on_termination_signals(*, stop_event: threading.Event) -> None:
    """Set `stop_event` on SIGTERM or SIGINT, so the job that runs finishes first."""

    def request_stop(signal_number: int, frame: FrameType | None) -> None:
        del frame  # required by the signal handler signature, not needed here
        logger.info("Worker got signal %d; stopping after the current job", signal_number)
        stop_event.set()

    for termination_signal in TERMINATION_SIGNALS:
        signal.signal(termination_signal, request_stop)


def main() -> None:
    """Run the worker process until it is told to stop."""
    settings = load_settings()
    configure_logging(settings=settings)
    stop_event = threading.Event()
    stop_on_termination_signals(stop_event=stop_event)
    run_worker(settings=settings, stop_event=stop_event)


if __name__ == "__main__":
    main()
