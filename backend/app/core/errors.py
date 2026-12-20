"""Error types that services raise and the API reports to the user.

Every error the user should see is a subclass of `OpenScoreError`. A subclass sets its
`error_code` and `http_status`; one exception handler in `app.api.error_responses` turns it
into the JSON error shape. This module has no HTTP framework imports, so services and the
worker can raise these errors without depending on FastAPI.
"""

from enum import StrEnum
from http import HTTPStatus
from typing import ClassVar


class ErrorCode(StrEnum):
    """Machine-readable error codes sent in the `code` field of an error response.

    Later features add their codes here (for example `job_state_conflict`).
    """

    INTERNAL_ERROR = "internal_error"


class OpenScoreError(Exception):
    """Base class of all errors that are reported to the user.

    The base class itself reports an internal error; subclasses override `error_code` and
    `http_status` with what the user should see.
    """

    error_code: ClassVar[ErrorCode] = ErrorCode.INTERNAL_ERROR
    http_status: ClassVar[HTTPStatus] = HTTPStatus.INTERNAL_SERVER_ERROR

    def __init__(self, *, message: str) -> None:
        """Create the error with a message that is shown to the user.

        Args:
            message: A short, user-facing explanation. Never put secrets or sheet contents in it.
        """
        super().__init__(message)
        self.message = message
