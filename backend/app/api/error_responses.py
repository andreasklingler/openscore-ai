"""The JSON error shape of the API and the exception handlers that produce it.

Every error answer has the shape `{"error": {"code": "...", "message": "..."}}`:

- an `OpenScoreError` answers with the code and HTTP status of its class,
- a request that fails validation answers 422 `invalid_request`, with `details` naming where
  the request is wrong (never the input values, which may contain sheet contents),
- an HTTP error raised by the framework (unknown route, wrong method) keeps its status, with a
  code for that status,
- any other exception answers 500 `internal_error` with a generic message.
"""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, TypeAdapter
from starlette.exceptions import HTTPException

from app.core.errors import ErrorCode, OpenScoreError

logger = logging.getLogger(__name__)

INVALID_REQUEST_MESSAGE = "The request is not valid."
INTERNAL_ERROR_MESSAGE = "An unexpected error occurred."
LOCATION_SEPARATOR = "."

ERROR_CODE_BY_FRAMEWORK_HTTP_STATUS = {
    HTTPStatus.NOT_FOUND: ErrorCode.NOT_FOUND,
    HTTPStatus.METHOD_NOT_ALLOWED: ErrorCode.METHOD_NOT_ALLOWED,
}


class ErrorLocationDetail(BaseModel):
    """One problem in a request: where it is (e.g. `body.page_count`) and what is wrong."""

    model_config = ConfigDict(frozen=True)

    location: str
    message: str


class ErrorDetail(BaseModel):
    """What went wrong: a stable code for the frontend and a message for the user."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode
    message: str
    details: list[ErrorLocationDetail] | None = None


class ErrorResponse(BaseModel):
    """Body of every error response of the API."""

    model_config = ConfigDict(frozen=True)

    error: ErrorDetail


class _FastApiValidationProblem(BaseModel):
    """The fields we use from one entry of FastAPI's validation errors; `input` is left out."""

    loc: tuple[str | int, ...]
    msg: str


_FAST_API_VALIDATION_PROBLEMS = TypeAdapter(list[_FastApiValidationProblem])


def error_location_details_from_validation_error(
    *, error: RequestValidationError
) -> list[ErrorLocationDetail]:
    """Describe each validation problem by its location and message, without input values."""
    problems = _FAST_API_VALIDATION_PROBLEMS.validate_python(error.errors())
    location_details: list[ErrorLocationDetail] = []
    for problem in problems:
        location_parts = [str(part) for part in problem.loc]
        location = LOCATION_SEPARATOR.join(location_parts)
        location_details.append(ErrorLocationDetail(location=location, message=problem.msg))
    return location_details


def _json_error_response(*, http_status: HTTPStatus, error_detail: ErrorDetail) -> JSONResponse:
    error_response = ErrorResponse(error=error_detail)
    content = error_response.model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=http_status, content=content)


async def handle_openscore_error(request: Request, error: Exception) -> JSONResponse:
    """Answer an `OpenScoreError` with the code and HTTP status of its class.

    Starlette types exception handlers with `Exception`; it only calls this handler for
    `OpenScoreError`, which the check below makes explicit for the type checker.
    """
    if not isinstance(error, OpenScoreError):
        raise error

    is_server_error = error.http_status >= HTTPStatus.INTERNAL_SERVER_ERROR
    log_level = logging.ERROR if is_server_error else logging.INFO
    logger.log(
        log_level,
        "Request to %s failed with %s",
        request.url.path,
        error.error_code,
    )
    error_detail = ErrorDetail(code=error.error_code, message=error.message)
    return _json_error_response(http_status=error.http_status, error_detail=error_detail)


async def handle_request_validation_error(request: Request, error: Exception) -> JSONResponse:
    """Answer a request that failed validation with 422 `invalid_request` and its locations."""
    if not isinstance(error, RequestValidationError):
        raise error

    logger.info("Request to %s failed validation", request.url.path)
    details = error_location_details_from_validation_error(error=error)
    error_detail = ErrorDetail(
        code=ErrorCode.INVALID_REQUEST,
        message=INVALID_REQUEST_MESSAGE,
        details=details,
    )
    return _json_error_response(
        http_status=HTTPStatus.UNPROCESSABLE_ENTITY, error_detail=error_detail
    )


def error_code_for_framework_http_status(*, http_status: HTTPStatus) -> ErrorCode:
    """Return the code for an HTTP error raised by the framework, not by our services.

    Only unknown routes and wrong methods are expected; any other client error counts as an
    invalid request, and any server error as an internal error.
    """
    known_error_code = ERROR_CODE_BY_FRAMEWORK_HTTP_STATUS.get(http_status)
    if known_error_code is not None:
        return known_error_code
    if http_status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return ErrorCode.INTERNAL_ERROR
    return ErrorCode.INVALID_REQUEST


async def handle_framework_http_error(request: Request, error: Exception) -> JSONResponse:
    """Answer an HTTP error raised by the framework, such as an unknown route, in our shape."""
    if not isinstance(error, HTTPException):
        raise error

    http_status = HTTPStatus(error.status_code)
    logger.info("Request to %s failed with HTTP %d", request.url.path, http_status)
    error_code = error_code_for_framework_http_status(http_status=http_status)
    error_detail = ErrorDetail(code=error_code, message=http_status.phrase)
    return _json_error_response(http_status=http_status, error_detail=error_detail)


async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Answer any other exception with 500 `internal_error` and a generic message.

    Only the exception type and the request path are logged: the exception text or the
    request body could contain sheet contents.
    """
    logger.error(
        "Request to %s failed with unexpected %s",
        request.url.path,
        type(error).__name__,
    )
    error_detail = ErrorDetail(code=ErrorCode.INTERNAL_ERROR, message=INTERNAL_ERROR_MESSAGE)
    return _json_error_response(
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR, error_detail=error_detail
    )


def register_error_handlers(*, app: FastAPI) -> None:
    """Register the exception handlers so every error answer uses the JSON error shape."""
    app.add_exception_handler(
        exc_class_or_status_code=OpenScoreError, handler=handle_openscore_error
    )
    app.add_exception_handler(
        exc_class_or_status_code=RequestValidationError, handler=handle_request_validation_error
    )
    app.add_exception_handler(
        exc_class_or_status_code=HTTPException, handler=handle_framework_http_error
    )
    app.add_exception_handler(exc_class_or_status_code=Exception, handler=handle_unexpected_error)
