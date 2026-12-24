"""Answers unexpected exceptions with 500 `internal_error` without leaking their text to logs.

A Starlette exception handler for `Exception` is not enough: Starlette's outermost middleware
raises the exception again after the handler answered, and the server then logs the full
traceback, whose message may contain sheet contents. This middleware sits inside that one, so
the exception stops here and only its type and the request path are logged.
"""

import logging
from http import HTTPStatus

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.error_responses import (
    ErrorDetail,
    json_error_response,
)
from app.domain.shared.errors import (
    ErrorCode,
)

logger = logging.getLogger(__name__)

INTERNAL_ERROR_MESSAGE = "An unexpected error occurred."


class UnexpectedErrorMiddleware:
    """ASGI middleware that turns any unhandled exception into the JSON error shape."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the application.

        Args:
            app: The inner ASGI application (Starlette passes it positionally).
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the request and answer 500 `internal_error` if it raises unexpectedly."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_has_started = False

        async def send_and_note_response_start(message: Message) -> None:
            nonlocal response_has_started
            if message["type"] == "http.response.start":
                response_has_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_response_start)
        # This is the outermost boundary for request errors: anything that reaches it is
        # unexpected, and letting it pass on would log its text.
        except Exception as error:  # noqa: BLE001 - see the comment above
            request_path = Request(scope).url.path
            logger.error(
                "Request to %s failed with unexpected %s",
                request_path,
                type(error).__name__,
            )
            if response_has_started:
                # Too late for an error answer; the server closes the connection.
                return
            error_detail = ErrorDetail(
                code=ErrorCode.INTERNAL_ERROR, message=INTERNAL_ERROR_MESSAGE
            )
            response = json_error_response(
                http_status=HTTPStatus.INTERNAL_SERVER_ERROR, error_detail=error_detail
            )
            await response(scope, receive, send)
