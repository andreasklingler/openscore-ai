"""Jobs and their pages: the states they go through and what is stored about them."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from http import HTTPStatus
from typing import NewType
from uuid import UUID

from app.domain.score.basics.provenance import FIRST_PAGE_NUMBER
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_int_in_range,
)

JobId = NewType("JobId", UUID)

MINIMUM_PAGE_COUNT = 1
# Longest upload file name that is stored; longer names are shortened when the job is created.
UPLOAD_FILE_NAME_MAX_LENGTH = 255
SHA256_HEX_PATTERN = re.compile(r"[0-9a-f]{64}")
# How often the worker may restart a job, or a page retry, that a crash interrupted. The
# recovery after that fails it instead, so work that keeps crashing the worker (for example
# out of memory) does not loop forever.
MAXIMUM_JOB_RECOVERIES = 2
MAXIMUM_OVERNIGHT_READ_RECOVERIES = 10
"""An overnight reading runs for hours, so ordinary restarts cut it off more often."""
MAXIMUM_PAGE_RETRY_RECOVERIES = 2


def require_sha256_hex(*, field_name: str, value: str) -> None:
    """Raise `InvalidDomainValueError` unless `value` is a SHA-256 as 64 lowercase hex digits.

    Args:
        field_name: Name of the checked field, used in the error message.
        value: The value to check, e.g. a file hash from the file store.
    """
    if SHA256_HEX_PATTERN.fullmatch(value) is None:
        message = f"{field_name} must be 64 lowercase hex digits, got {value!r}"
        raise InvalidDomainValueError(message)


class JobState(StrEnum):
    """Where a job is in its lifecycle.

    `uploaded -> preparing -> surveying -> transcribing -> ready_for_review`, with
    `ready_for_review <-> retrying_page` for page retries. `preparing`, `surveying` and
    `transcribing` can end in `failed`. A job the user wants to check first waits in
    `awaiting_choice` between `surveying` and `transcribing`.
    """

    UPLOADED = "uploaded"
    PREPARING = "preparing"
    SURVEYING = "surveying"
    AWAITING_CHOICE = "awaiting_choice"
    TRANSCRIBING = "transcribing"
    READY_FOR_REVIEW = "ready_for_review"
    RETRYING_PAGE = "retrying_page"
    FAILED = "failed"


# The states a job is in only while a worker runs it; a crash can leave a job in them.
RUNNING_JOB_STATES = frozenset({JobState.PREPARING, JobState.SURVEYING, JobState.TRANSCRIBING})
# A job can be deleted only while no worker runs it or is about to read one of its pages.
DELETABLE_JOB_STATES = frozenset(
    {
        JobState.UPLOADED,
        JobState.AWAITING_CHOICE,
        JobState.READY_FOR_REVIEW,
        JobState.FAILED,
    }
)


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
    WORKER_CRASHED = "worker_crashed"
    INTERNAL_ERROR = "internal_error"


class JobFailureReason(StrEnum):
    """Why a job failed. Shown to the user, so a failed job explains itself."""

    PDF_UNREADABLE = "pdf_unreadable"
    ALL_PAGES_FAILED = "all_pages_failed"
    NO_MUSIC_FOUND = "no_music_found"
    INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True, slots=True, kw_only=True)
class Job:
    """One uploaded PDF and how far its conversion got.

    Attributes:
        id: Unique id of the job.
        upload_file_name: The file name the user uploaded, shown in the job list.
        pdf_sha256: Hex SHA-256 of the PDF; the PDF's key in the file store.
        state: Where the job is in its lifecycle.
        failure_reason: Why the job failed. Set exactly when `state` is `failed`.
        page_count: Number of pages in the PDF, unknown until the pages are prepared.
        tokens_used: AI tokens spent on this job so far, failed attempts included.
        recovery_count: How often the worker restarted the job after a crash interrupted it,
            at most `MAXIMUM_JOB_RECOVERIES`.
        created_at: When the job was created, in UTC.
        updated_at: When the job last changed, in UTC.
        coloured_note_count: Doubtful notes at the last check of the score, None before the
            first one.
    """

    id: JobId
    upload_file_name: str
    pdf_sha256: str
    state: JobState
    failure_reason: JobFailureReason | None
    page_count: int | None
    tokens_used: int
    recovery_count: int
    created_at: datetime
    updated_at: datetime
    coloured_note_count: int | None = None

    def __post_init__(self) -> None:
        """Check the PDF hash, that the failure reason matches the state, and the counts."""
        require_sha256_hex(field_name="pdf_sha256", value=self.pdf_sha256)
        is_failed = self.state is JobState.FAILED
        has_failure_reason = self.failure_reason is not None
        if is_failed != has_failure_reason:
            message = f"a job has a failure reason exactly when it failed, state {self.state}"
            raise InvalidDomainValueError(message)
        if self.page_count is not None:
            require_at_least(
                field_name="page_count", value=self.page_count, minimum=MINIMUM_PAGE_COUNT
            )
        require_at_least(field_name="tokens_used", value=self.tokens_used, minimum=0)
        require_int_in_range(
            field_name="recovery_count",
            value=self.recovery_count,
            allowed_values=range(MAXIMUM_JOB_RECOVERIES + 1),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class JobPage:
    """One page of a job and how far its transcription got.

    Attributes:
        job_id: The job the page belongs to.
        page_number: The page in the uploaded PDF, counted from 1.
        image_sha256: Hex SHA-256 of the prepared page image; its key in the file store.
        status: Where the page is in transcription.
        failure_reason: Why the page could not be read. Set exactly when `status` is `failed`.
        retry_recovery_count: How often the worker queued a retry of this page again after a
            crash interrupted it, at most `MAXIMUM_PAGE_RETRY_RECOVERIES`.
    """

    job_id: JobId
    page_number: int
    image_sha256: str
    status: PageStatus
    failure_reason: PageFailureReason | None
    retry_recovery_count: int

    def __post_init__(self) -> None:
        """Check the page number, the image hash, the failure reason and the recovery count."""
        require_sha256_hex(field_name="image_sha256", value=self.image_sha256)
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        is_failed = self.status is PageStatus.FAILED
        has_failure_reason = self.failure_reason is not None
        if is_failed != has_failure_reason:
            message = f"a page has a failure reason exactly when it failed, status {self.status}"
            raise InvalidDomainValueError(message)
        require_int_in_range(
            field_name="retry_recovery_count",
            value=self.retry_recovery_count,
            allowed_values=range(MAXIMUM_PAGE_RETRY_RECOVERIES + 1),
        )


def page_numbers_missing_from_score(pages: Iterable[JobPage]) -> frozenset[int]:
    """Return the pages of a transcribed job that are missing from its score.

    A page counts as missing whenever its status is not `ok`: it failed, its retry is queued,
    or it is being read again in a retry.

    Args:
        pages: The pages of a job that has a score, in any order.

    Returns:
        The numbers of the missing pages.
    """
    return frozenset(page.page_number for page in pages if page.status is not PageStatus.OK)


class JobNotFoundError(OpenScoreError):
    """No job has the requested id."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


class JobPageNotFoundError(OpenScoreError):
    """The job has no page with the requested number."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


class JobStateConflictError(OpenScoreError):
    """The job's state does not allow the request, e.g. reviewing a job still being read."""

    error_code = ErrorCode.JOB_STATE_CONFLICT
    http_status = HTTPStatus.CONFLICT


def require_job_state_in(*, job: Job, allowed_states: frozenset[JobState]) -> None:
    """Raise `JobStateConflictError` unless the job is in one of `allowed_states`."""
    if job.state not in allowed_states:
        message = f"This is not possible while the job is {job.state}."
        raise JobStateConflictError(message=message)


class PageNotFailedError(OpenScoreError):
    """Only a failed page can be read again; this one was read or is already queued."""

    error_code = ErrorCode.PAGE_NOT_FAILED
    http_status = HTTPStatus.CONFLICT
