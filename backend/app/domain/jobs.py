"""The states a job and its pages go through."""

from enum import StrEnum


class JobState(StrEnum):
    """Where a job is in its lifecycle.

    `uploaded -> preparing -> transcribing -> ready_for_review -> reviewed`, with
    `ready_for_review <-> retrying_page` for page retries. `preparing` and `transcribing` can end
    in `failed`.
    """

    UPLOADED = "uploaded"
    PREPARING = "preparing"
    TRANSCRIBING = "transcribing"
    READY_FOR_REVIEW = "ready_for_review"
    RETRYING_PAGE = "retrying_page"
    REVIEWED = "reviewed"
    FAILED = "failed"


class PageStatus(StrEnum):
    """Where one page is in transcription. A failed page does not fail the job."""

    PENDING = "pending"
    READING = "reading"
    OK = "ok"
    FAILED = "failed"
    RETRY_QUEUED = "retry_queued"


class PageFailureReason(StrEnum):
    """Why a page could not be read."""

    REFUSED = "refused"
    INVALID_OUTPUT = "invalid_output"
    BUDGET_EXCEEDED = "budget_exceeded"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    REQUEST_REJECTED = "request_rejected"
    OUTPUT_TRUNCATED = "output_truncated"
