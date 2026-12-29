"""Part sheets: further PDFs of a job, each one singer's or instrument's music.

The job's own PDF is the full score, source 1. Part sheets count from 2 and are read into a
score of their own, which only serves to check the full score
(docs/spec/roadmap/v5-part-sheets.md).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from http import HTTPStatus

from app.domain.jobs.job import (
    MAXIMUM_JOB_RECOVERIES,
    MINIMUM_PAGE_COUNT,
    JobFailureReason,
    JobId,
    require_sha256_hex,
)
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.provenance import FIRST_PART_SHEET_SOURCE_NUMBER
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_int_in_range,
)


class PartSheetState(StrEnum):
    """How far reading a part sheet got: `uploaded -> reading -> read` or `failed`."""

    UPLOADED = "uploaded"
    READING = "reading"
    READ = "read"
    FAILED = "failed"


class PartSheetCheckState(StrEnum):
    """Where the AI's check of a matched sheet against the score stands: `waiting -> checking`."""

    WAITING = "waiting"
    CHECKING = "checking"


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheet:
    """One further PDF of a job and how far reading it got.

    Attributes:
        job_id: The job it checks.
        source_number: Which of the job's PDFs it is, from 2. Never used again in the job.
        upload_file_name: The file name the user uploaded.
        pdf_sha256: Hex SHA-256 of the PDF; its key in the file store.
        state: How far reading got.
        failure_reason: Why it could not be read. Set exactly when `state` is `failed`.
        page_count: Number of pages, unknown until the pages are prepared.
        matched_part_id: The part of the score the user said this sheet is, if they did.
        recovery_count: How often the worker started reading it again after a crash.
        created_at: When it was uploaded, in UTC.
        updated_at: When it last changed, in UTC.
        check_state: Set while the AI's check against the score is still to be done.
        merged_version: The score version that adding the sheet's pages to the score made;
            None while they are not part of the score.
    """

    job_id: JobId
    source_number: int
    upload_file_name: str
    pdf_sha256: str
    state: PartSheetState
    failure_reason: JobFailureReason | None
    page_count: int | None
    matched_part_id: ElementId | None
    recovery_count: int
    created_at: datetime
    updated_at: datetime
    check_state: PartSheetCheckState | None = None
    merged_version: ScoreVersion | None = None

    def __post_init__(self) -> None:
        """Check the source number, hash, failure reason, page count and recovery count."""
        require_at_least(
            field_name="source_number",
            value=self.source_number,
            minimum=FIRST_PART_SHEET_SOURCE_NUMBER,
        )
        require_sha256_hex(field_name="pdf_sha256", value=self.pdf_sha256)
        is_failed = self.state is PartSheetState.FAILED
        has_failure_reason = self.failure_reason is not None
        if is_failed != has_failure_reason:
            message = f"a part sheet has a failure reason exactly when it failed, {self.state}"
            raise InvalidDomainValueError(message)
        if self.page_count is not None:
            require_at_least(
                field_name="page_count", value=self.page_count, minimum=MINIMUM_PAGE_COUNT
            )
        if self.matched_part_id is not None:
            require_valid_element_id(self.matched_part_id)
        require_int_in_range(
            field_name="recovery_count",
            value=self.recovery_count,
            allowed_values=range(MAXIMUM_JOB_RECOVERIES + 1),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetKey:
    """Names one part sheet of one job."""

    job_id: JobId
    source_number: int


class PartSheetNotFoundError(OpenScoreError):
    """The job has no part sheet with the requested source number."""

    error_code = ErrorCode.NOT_FOUND
    http_status = HTTPStatus.NOT_FOUND


class TooManyPartSheetsError(OpenScoreError):
    """The job already has as many part sheets as it can have."""

    error_code = ErrorCode.INVALID_UPLOAD
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


class UnknownScorePartError(OpenScoreError):
    """The score has no part with the id a part sheet was matched to."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


class PartSheetNotReadError(OpenScoreError):
    """A part sheet can be matched to a part only once it was read."""

    error_code = ErrorCode.JOB_STATE_CONFLICT
    http_status = HTTPStatus.CONFLICT


class ScanPlacementConflictError(OpenScoreError):
    """The scan cannot be added to the score, or taken out of it, as things are."""

    error_code = ErrorCode.JOB_STATE_CONFLICT
    http_status = HTTPStatus.CONFLICT
