"""Entry point of the job worker process: `python -m app.worker_main` from `backend/`.

Reads the settings, configures logging, recovers jobs a crash left behind and runs jobs
until the process gets SIGTERM or SIGINT (Ctrl+C). The database must be migrated first
(`alembic upgrade head`).
"""

import asyncio
import logging
import signal
import threading
from dataclasses import replace
from types import FrameType

from app.core.config import AppSettings, load_settings
from app.core.logging_setup import configure_logging
from app.llm.calls.client import CompletionWindow
from app.llm.calls.delayed_client import DelayedLlmClient
from app.llm.providers.unconfigured_client import create_llm_client_or_stand_in
from app.services.worker.worker import JobWorker, WorkerDependencies, WorkerLane
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore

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
            lane=WorkerLane.DAYTIME
            if settings.overnight_reading_enabled
            else WorkerLane.EVERYTHING,
        )
        worker = JobWorker(dependencies=dependencies)
        logger.info("Worker started")
        worker.recover_interrupted_jobs()
        if settings.overnight_reading_enabled:
            start_overnight_lane(dependencies=dependencies, stop_event=stop_event)
        worker.run_until_stopped(stop_event=stop_event)
    engine.dispose()
    logger.info("Worker stopped")


def start_overnight_lane(*, dependencies: WorkerDependencies, stop_event: threading.Event) -> None:
    """Read the overnight jobs beside the other work, on a thread of their own.

    The thread is a daemon: a stop must not wait hours for an answer. A job cut off this way is
    recovered, and its open requests are sent again, at the next start.
    """
    thread = threading.Thread(
        target=run_overnight_lane,
        kwargs={"dependencies": dependencies, "stop_event": stop_event},
        daemon=True,
    )
    thread.start()


def run_overnight_lane(*, dependencies: WorkerDependencies, stop_event: threading.Event) -> None:
    """Run overnight jobs until `stop_event` is set, with a delayed AI client of its own."""
    try:
        delayed_client = DelayedLlmClient(
            client=create_llm_client_or_stand_in(settings=dependencies.settings),
            completion_window=CompletionWindow.EIGHT_HOURS,
        )
        with asyncio.Runner() as event_loop_runner:
            overnight_dependencies = replace(
                dependencies,
                llm_client=delayed_client,
                event_loop_runner=event_loop_runner,
                lane=WorkerLane.OVERNIGHT,
            )
            JobWorker(dependencies=overnight_dependencies).run_until_stopped(stop_event=stop_event)
    finally:
        # A lane that ends on its own, e.g. on a database error, stops the whole worker, so it
        # is restarted instead of leaving overnight jobs waiting for good.
        stop_event.set()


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
