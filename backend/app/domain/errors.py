"""Error types that the domain and services raise and the API reports to the user.

Domain code and services raise subclasses of `OpenScoreError` for every error the user should
see. A subclass sets its `error_code` and `http_status`; an exception handler in
`app.api.error_responses` turns it into the JSON error shape. The module lives in `domain` and
imports only the standard library, so every layer (domain, services, worker) can raise these
errors. Invariant violations in domain constructors stay plain `ValueError`s: they are bugs,
not user errors, and answer 500 `internal_error`.
"""

from enum import StrEnum
from http import HTTPStatus
from typing import ClassVar


class ErrorCode(StrEnum):
    """Machine-readable error codes sent in the `code` field of an error response.

    Later features add their codes here.
    """

    INVALID_REQUEST = "invalid_request"
    INVALID_UPLOAD = "invalid_upload"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    INTERNAL_ERROR = "internal_error"
    LLM_NOT_CONFIGURED = "llm_not_configured"
    LLM_CALL_FAILED = "llm_call_failed"
    UNSUPPORTED_SCORE_FOR_EXPORT = "unsupported_score_for_export"
    LLM_OUTPUT_INVALID = "llm_output_invalid"
    SHEET_BUDGET_EXCEEDED = "sheet_budget_exceeded"
    SCORE_VERSION_CONFLICT = "score_version_conflict"
    JOB_STATE_CONFLICT = "job_state_conflict"
    ISSUE_NOT_OPEN = "issue_not_open"
    NO_SUGGESTED_FIX = "no_suggested_fix"
    USE_PAGE_RETRY = "use_page_retry"
    PAGE_NOT_FAILED = "page_not_failed"


class OpenScoreError(Exception):
    """Base class of all errors that are reported to the user.

    Raise a subclass, never this class: each subclass overrides `error_code` and `http_status`
    with what the user should see. The defaults only make a forgotten override safe: it is
    reported as an internal error.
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
