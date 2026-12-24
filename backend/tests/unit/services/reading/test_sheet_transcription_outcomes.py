from dataclasses import replace
from typing import get_args
from uuid import UUID

import pytest

from app.domain.jobs.job import JobId, PageFailureReason
from app.domain.shared.validation import InvalidDomainValueError
from app.domain.sheet.pages import FailedPage, MultiStaffPage
from app.llm.calls.client import NO_TOKENS_USED
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import InMemorySheetBudget
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.services.reading.transcription.page_to_read import PAGE_READING_ERRORS
from app.services.reading.transcription.transcription_types import (
    IgnorePageProgress,
    PageReadingError,
    SheetPage,
    SheetReadability,
    SheetTranscriptionRequest,
    page_failure_reason_for_error,
    sheet_readability_of_pages,
)
from tests.unit.llm.transcription.sample_outputs import (
    page_from_output,
    sample_one_note_page,
    validated,
)

JOB_ID = JobId(UUID("12345678-1234-5678-1234-567812345678"))
SETTINGS = TranscriptionSettings(
    model="gpt-test",
    temperature=0,
    max_output_tokens=4000,
    timeout_seconds=60,
    max_attempts=1,
    retry_base_delay_seconds=0,
)


def page_with_music(*, page_number: int) -> MultiStaffPage:
    return page_from_output(
        output=validated(sample_one_note_page()),
        page_number=page_number,
    )


def failed_page(*, page_number: int) -> FailedPage:
    return FailedPage(page_number=page_number, reason=PageFailureReason.REFUSED)


@pytest.mark.parametrize(
    ("error", "expected_reason"),
    [
        (
            TransientLlmError(message="", usage=NO_TOKENS_USED),
            PageFailureReason.PROVIDER_UNAVAILABLE,
        ),
        (LlmRefusalError(message="", usage=NO_TOKENS_USED), PageFailureReason.REFUSED),
        (
            LlmRequestRejectedError(message="", usage=NO_TOKENS_USED),
            PageFailureReason.REQUEST_REJECTED,
        ),
        (
            LlmOutputTruncatedError(message="", usage=NO_TOKENS_USED),
            PageFailureReason.OUTPUT_TRUNCATED,
        ),
        (InvalidLlmOutputError(message=""), PageFailureReason.INVALID_OUTPUT),
        (SheetBudgetExceededError(message=""), PageFailureReason.BUDGET_EXCEEDED),
    ],
)
def test_each_page_reading_error_has_its_failure_reason(
    error: PageReadingError, expected_reason: PageFailureReason
) -> None:
    assert page_failure_reason_for_error(error) is expected_reason


def test_a_sheet_with_a_measure_on_any_read_page_is_readable() -> None:
    pages = [failed_page(page_number=1), page_with_music(page_number=2)]

    assert sheet_readability_of_pages(pages) is SheetReadability.READABLE


def test_a_sheet_without_read_pages_has_all_pages_failed() -> None:
    pages = [failed_page(page_number=1), failed_page(page_number=2)]

    assert sheet_readability_of_pages(pages) is SheetReadability.ALL_PAGES_FAILED


def test_a_sheet_whose_read_pages_hold_no_measures_has_no_music() -> None:
    pages = [failed_page(page_number=1), MultiStaffPage(page_number=2, systems=())]

    assert sheet_readability_of_pages(pages) is SheetReadability.NO_MUSIC_FOUND


def sheet_request(*, pages: tuple[SheetPage, ...]) -> SheetTranscriptionRequest:
    return SheetTranscriptionRequest(
        job_id=JOB_ID,
        pages=pages,
        settings=SETTINGS,
        budget=InMemorySheetBudget(token_limit=1, tokens_already_used=0),
    )


def test_a_sheet_request_needs_a_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="at least one page"):
        sheet_request(pages=())


def test_a_sheet_request_rejects_a_page_number_twice() -> None:
    page = SheetPage(page_number=1, png_bytes=b"png", page_layout=None)

    with pytest.raises(InvalidDomainValueError, match="page numbers must be unique"):
        sheet_request(pages=(page, page))


def test_a_sheet_request_reads_at_least_one_page_at_once() -> None:
    request = sheet_request(pages=(SheetPage(page_number=1, png_bytes=b"png", page_layout=None),))

    with pytest.raises(InvalidDomainValueError, match="parallel_pages must be at least 1"):
        replace(request, parallel_pages=0)


def test_a_sheet_request_ignores_progress_unless_told_otherwise() -> None:
    request = sheet_request(pages=(SheetPage(page_number=1, png_bytes=b"png", page_layout=None),))

    assert isinstance(request.progress, IgnorePageProgress)
    request.progress.page_started(page_number=1)
    request.progress.page_finished(page=failed_page(page_number=1))


def test_a_sheet_page_is_counted_from_1_and_keeps_its_image_out_of_repr() -> None:
    with pytest.raises(InvalidDomainValueError):
        SheetPage(page_number=0, png_bytes=b"png", page_layout=None)
    assert "secret" not in repr(SheetPage(page_number=1, png_bytes=b"secret", page_layout=None))


def test_the_caught_page_reading_errors_are_the_classes_of_the_type_alias() -> None:
    assert set(PAGE_READING_ERRORS) == set(get_args(PageReadingError.__value__))
