"""Logging setup for the API and the worker.

Development logs are readable text; production logs are one JSON object per line. Never log
secrets, API keys or sheet contents; log ids instead (see docs/conventions.md, section 3).
The module is not called `logging` so it does not shadow the standard library module.
"""

import json
import logging
from datetime import UTC, datetime
from typing import override

from app.core.config import (
    AppSettings,
    LogFormat,
)

TEXT_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

# uvicorn attaches its own text handlers to these loggers and stops them from propagating.
UVICORN_LOGGER_NAMES = ("uvicorn", "uvicorn.error", "uvicorn.access")


class JsonLogFormatter(logging.Formatter):
    """Writes each log record as one JSON object on one line."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        """Return the record as a JSON object with time, level, logger name and message."""
        timestamp = datetime.fromtimestamp(record.created, tz=UTC)
        log_entry: dict[str, str] = {
            "timestamp": timestamp.isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info is not None:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry)


def log_formatter_for_format(*, log_format: LogFormat) -> logging.Formatter:
    """Return the formatter that writes records in the given format."""
    match log_format:
        case LogFormat.TEXT:
            return logging.Formatter(fmt=TEXT_LOG_FORMAT)
        case LogFormat.JSON:
            return JsonLogFormatter()


def route_uvicorn_logs_to_root_logger() -> None:
    """Remove uvicorn's own handlers so its server and access logs use our format."""
    for logger_name in UVICORN_LOGGER_NAMES:
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True


def configure_logging(*, settings: AppSettings) -> None:
    """Send all log records at or above the configured level to stderr in the configured format.

    Replaces any handlers already on the root logger, so calling it twice is safe. uvicorn's
    loggers are routed through the root logger too, so production logs are all JSON.
    """
    formatter = log_formatter_for_format(log_format=settings.log_format)
    stderr_handler = logging.StreamHandler()
    stderr_handler.setFormatter(formatter)
    logging.basicConfig(level=settings.log_level, handlers=[stderr_handler], force=True)
    route_uvicorn_logs_to_root_logger()
