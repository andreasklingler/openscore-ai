"""The JSON error shape of the API and the one exception handler that produces it.

Every `OpenScoreError` becomes `{"error": {"code": "...", "message": "..."}}` with the
HTTP status of its class.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.errors import ErrorCode, OpenScoreError

logger = logging.getLogger(__name__)


class ErrorDetail(BaseModel):
    """What went wrong: a stable code for the frontend and a message for the user."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    """Body of every error response of the API."""

    model_config = ConfigDict(frozen=True)

    error: ErrorDetail


def error_response_from_openscore_error(*, error: OpenScoreError) -> ErrorResponse:
    """Build the response body for an error raised by a service."""
    detail = ErrorDetail(code=error.error_code, message=error.message)
    return ErrorResponse(error=detail)


async def handle_openscore_error(request: Request, error: Exception) -> JSONResponse:
    """Turn an `OpenScoreError` raised while handling a request into a JSON error response.

    Starlette types exception handlers with `Exception`; it only calls this handler for
    `OpenScoreError`, which the check below makes explicit for the type checker.
    """
    if not isinstance(error, OpenScoreError):
        raise error

    logger.info(
        "Request %s %s failed with %s",
        request.method,
        request.url.path,
        error.error_code,
    )
    error_response = error_response_from_openscore_error(error=error)
    return JSONResponse(status_code=error.http_status, content=error_response.model_dump())


def register_error_handler(*, app: FastAPI) -> None:
    """Register the exception handler for `OpenScoreError` on the application."""
    app.add_exception_handler(OpenScoreError, handle_openscore_error)
