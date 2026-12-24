"""One page on its way through the transcription: what reading it needs and what came out."""

import logging
from dataclasses import dataclass, replace
from itertools import product

from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobId
from app.domain.sheet.pages import FailedPage
from app.domain.sheet.reading_choice import ReadingChoice
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.domain.sheet.system_selection import SystemToRead
from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import SheetBudget
from app.llm.transcription.conversion.reading_format import PageReading
from app.llm.transcription.marks.marks_merge import marked_output_of_notes_and_marks
from app.llm.transcription.marks.marks_stage import PageMarks
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.stage import PageTranscriptionRequest, StoredTranscription
from app.llm.transcription.schemas.voiced_output_schema import VoicedPageOutput
from app.services.reading.arrangement.sheet_arrangement import ReadSheetPage
from app.services.reading.transcription.transcription_types import (
    PageOutcome,
    PageReadingCost,
    PageReadingError,
    SheetPage,
    page_failure_reason_for_error,
)

logger = logging.getLogger(__name__)


# The same classes as `PageReadingError`, as a tuple for `except`; a unit test keeps them equal.
PAGE_READING_ERRORS = (
    TransientLlmError,
    LlmRefusalError,
    LlmRequestRejectedError,
    LlmOutputTruncatedError,
    InvalidLlmOutputError,
    SheetBudgetExceededError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class NotesAnswer:
    """The notes the AI read, whether they were stored before, and the calls not used."""

    result: StoredTranscription
    from_stored_result: bool
    unused_calls: tuple[LlmCallProvenance, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PageWithCost:
    """One page as read, with the cost of its AI answer; a page without an answer has none."""

    page: ReadSheetPage | FailedPage
    cost: PageReadingCost | None


@dataclass(frozen=True, slots=True, kw_only=True)
class NotesReading:
    """A page whose notes are read, with what the further calls added so far."""

    page: ReadSheetPage
    cost: PageReadingCost
    notes: VoicedPageOutput


@dataclass(frozen=True, slots=True, kw_only=True)
class PageToRead:
    """One page of a sheet together with what reading it needs."""

    sheet_page: SheetPage
    image_hash: ContentHash
    job_id: JobId
    settings: TranscriptionSettings
    budget: SheetBudget
    reading_choice: ReadingChoice | None
    lyrics_language: LyricsLanguage | None
    only_system: SystemToRead | None = None


def settings_read_before(settings: TranscriptionSettings) -> tuple[TranscriptionSettings, ...]:
    """The settings a stored page may have been read with: the current ones first.

    Every switch that changes what is stored can have been the other way when the job was read.
    """
    switches = product(
        (settings.short_answers, not settings.short_answers),
        (settings.ledger_line_rule, not settings.ledger_line_rule),
        (settings.full_size_images, not settings.full_size_images),
    )
    return tuple(
        replace(
            settings,
            short_answers=short_answers,
            ledger_line_rule=ledger_line_rule,
            full_size_images=full_size_images,
        )
        for short_answers, ledger_line_rule, full_size_images in switches
    )


def page_reading_cost(
    *, page_number: int, result: StoredTranscription, from_stored_result: bool
) -> PageReadingCost:
    """Take the tokens and duration of the call that made the page's AI answer."""
    provenance = result.provenance
    return PageReadingCost(
        page_number=page_number,
        input_tokens=provenance.input_tokens,
        output_tokens=provenance.output_tokens,
        call_duration_seconds=provenance.call_duration_seconds,
        from_stored_result=from_stored_result,
    )


def failed_page(*, page_to_read: PageToRead, error: PageReadingError) -> FailedPage:
    """Record why the page could not be read. Only the reason is logged, never the message."""
    reason = page_failure_reason_for_error(error)
    logger.info(
        "Page failed job_id=%s page_number=%d reason=%s",
        page_to_read.job_id,
        page_to_read.sheet_page.page_number,
        reason,
    )
    return FailedPage(page_number=page_to_read.sheet_page.page_number, reason=reason)


def log_page_outcome(*, page_to_read: PageToRead, outcome: PageOutcome) -> None:
    """Log job, page and how the page was read; never the page's contents."""
    logger.info(
        "Page read job_id=%s page_number=%d outcome=%s",
        page_to_read.job_id,
        page_to_read.sheet_page.page_number,
        outcome,
    )


def page_request(page_to_read: PageToRead) -> PageTranscriptionRequest:
    """Return what the transcription stage needs to read this page."""
    return PageTranscriptionRequest(
        job_id=page_to_read.job_id,
        page_number=page_to_read.sheet_page.page_number,
        page_image_png=page_to_read.sheet_page.png_bytes,
        settings=page_to_read.settings,
        budget=page_to_read.budget,
        page_layout=page_to_read.sheet_page.page_layout,
        reading_choice=page_to_read.reading_choice,
        only_system=page_to_read.only_system,
    )


def with_marks(*, notes: VoicedPageOutput, marks: PageMarks | None) -> PageReading:
    """Return the notes with their marks, or as they are without them."""
    if marks is None:
        return notes
    return marked_output_of_notes_and_marks(notes=notes, marks=marks.output)


def cost_with_call(
    *, cost: PageReadingCost, provenance: LlmCallProvenance, from_stored_result: bool
) -> PageReadingCost:
    """Add the tokens and duration of a further call to the cost of the page so far."""
    duration = None
    if cost.call_duration_seconds is not None and provenance.call_duration_seconds is not None:
        duration = cost.call_duration_seconds + provenance.call_duration_seconds
    return PageReadingCost(
        page_number=cost.page_number,
        input_tokens=cost.input_tokens + provenance.input_tokens,
        output_tokens=cost.output_tokens + provenance.output_tokens,
        call_duration_seconds=duration,
        from_stored_result=cost.from_stored_result and from_stored_result,
    )
