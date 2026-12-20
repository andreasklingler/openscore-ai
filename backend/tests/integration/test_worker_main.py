import signal
import threading
from collections.abc import Iterator

import pytest

from app.core.config import AppSettings
from app.worker_main import TERMINATION_SIGNALS, run_worker, stop_on_termination_signals


@pytest.fixture
def restore_signal_handlers() -> Iterator[None]:
    original_handlers = {
        termination_signal: signal.getsignal(termination_signal)
        for termination_signal in TERMINATION_SIGNALS
    }
    yield
    for termination_signal, original_handler in original_handlers.items():
        signal.signal(termination_signal, original_handler)


def test_run_worker_returns_when_the_stop_event_is_set(app_settings: AppSettings) -> None:
    stop_event = threading.Event()
    stop_event.set()

    run_worker(settings=app_settings, stop_event=stop_event)

    assert stop_event.is_set()


@pytest.mark.usefixtures("restore_signal_handlers")
def test_sigterm_sets_the_stop_event() -> None:
    stop_event = threading.Event()
    stop_on_termination_signals(stop_event=stop_event)

    signal.raise_signal(signal.SIGTERM)

    assert stop_event.is_set()
