import json
import logging
import sys
from collections.abc import Iterator

import pytest

from app.core.config import (
    AppSettings,
    LogFormat,
    LogLevel,
)
from app.core.logging_setup import (
    JsonLogFormatter,
    configure_logging,
    log_formatter_for_format,
)


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    root_logger = logging.getLogger()
    original_handlers = list(root_logger.handlers)
    original_level = root_logger.level
    yield
    root_logger.handlers[:] = original_handlers
    root_logger.setLevel(original_level)


def _record_with_message(*, message: str) -> logging.LogRecord:
    return logging.LogRecord(
        name="app.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=None,
        exc_info=None,
    )


def test_json_formatter_writes_one_json_object_per_record() -> None:
    record = _record_with_message(message="Job 7 started")

    formatted = JsonLogFormatter().format(record)

    log_entry = json.loads(formatted)
    assert log_entry["level"] == "WARNING"
    assert log_entry["logger"] == "app.test"
    assert log_entry["message"] == "Job 7 started"
    assert "timestamp" in log_entry
    assert "\n" not in formatted


def test_json_formatter_includes_exception() -> None:
    record = _record_with_message(message="Job 7 failed")
    try:
        raise ValueError("bad page")
    except ValueError:
        record.exc_info = sys.exc_info()

    log_entry = json.loads(JsonLogFormatter().format(record))

    assert "ValueError: bad page" in log_entry["exception"]


def test_text_formatter_writes_level_logger_and_message() -> None:
    formatter = log_formatter_for_format(log_format=LogFormat.TEXT)
    record = _record_with_message(message="Job 7 started")

    formatted = formatter.format(record)

    assert formatted.endswith("WARNING app.test: Job 7 started")


@pytest.mark.usefixtures("restore_root_logger")
def test_configure_logging_sets_level_and_format_on_root_logger() -> None:
    settings = AppSettings(log_level=LogLevel.WARNING, log_format=LogFormat.JSON)

    configure_logging(settings=settings)

    root_logger = logging.getLogger()
    assert root_logger.level == logging.WARNING
    assert len(root_logger.handlers) == 1
    assert isinstance(root_logger.handlers[0].formatter, JsonLogFormatter)


@pytest.mark.usefixtures("restore_root_logger")
def test_configure_logging_routes_uvicorn_logs_to_root_logger() -> None:
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.addHandler(logging.NullHandler())
    access_logger.propagate = False
    settings = AppSettings(log_level=LogLevel.INFO, log_format=LogFormat.JSON)

    configure_logging(settings=settings)

    assert access_logger.handlers == []
    assert access_logger.propagate
