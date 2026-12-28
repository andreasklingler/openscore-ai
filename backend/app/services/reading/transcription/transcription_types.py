"""What the transcription service is asked for and what it answers."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import chain
from typing import Protocol, assert_never

from app.domain.jobs.content_hash import ContentHash
from app.domain.jobs.job import JobId, JobPage, PageFailureReason
from app.domain.score.basics.provenance import FIRST_PAGE_NUMBER
from app.domain.shared.validation import InvalidDomainValueError, require_at_least, require_unique
from app.domain.sheet.layout import PageLayout
from app.domain.sheet.pages import FailedPage, MultiStaffPage
from app.domain.sheet.reading_choice import ReadingChoice
from app.domain.sheet.sheet_survey import LyricsLanguage
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import SheetBudget
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.services.reading.arrangement.sheet_arrangement import ReadSheetPage
from app.storage.engine.file_store import FileStore

ONE_PAGE_AT_A_TIME = 1
"""The smallest number of parallel pages, and what a request uses unless told otherwise."""

type PageReadingError = (
    TransientLlmError
    | LlmRefusalError
    | LlmRequestRejectedError
    | LlmOutputTruncatedError
    | InvalidLlmOutputError
    | SheetBudgetExceededError
)
"""The errors that fail one page instead of the whole sheet (the errors table of the spec)."""

# The same classes as `PageReadingError`, as a tuple for `except`; a unit test keeps them equal.
PAGE_READING_ERRORS = (
    TransientLlmError,
    LlmRefusalError,
    LlmRequestRejectedError,
    LlmOutputTruncatedError,
    InvalidLlmOutputError,
    SheetBudgetExceededError,
)


class PageOutcome(StrEnum):
    """How a page that was read got its AI output, as logged. Failed pages log their reason."""

    STORED_RESULT = "stored_result"
    NEW_RESULT = "new_result"


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetPage:
    """One prepared page of a sheet, ready to be read.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        png_bytes: The rendered page image. Left out of `repr`, so it never ends up in a log.
        page_layout: The systems and staves found on the image, or None to read the page
            without a layout hint.
    """

    page_number: int
    png_bytes: bytes = field(repr=False)
    page_layout: PageLayout | None

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


def load_sheet_page(
    *, page: JobPage, page_layout: PageLayout | None, file_store: FileStore
) -> SheetPage:
    """Load the prepared image of a job's page and join it with its stored layout."""
    image_hash = ContentHash(sha256_hex=page.image_sha256)
    png_bytes = file_store.load_page_image(image_hash=image_hash)
    return SheetPage(page_number=page.page_number, png_bytes=png_bytes, page_layout=page_layout)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredPageImage:
    """A page that was read before, named by what its stored result's key is built from.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        image_hash: The content hash of the page image.
        page_layout: The layout the page was read with, or None if it was read without one.
        lyrics_language: The language its words were read with, if known.
    """

    page_number: int
    image_hash: ContentHash
    page_layout: PageLayout | None
    lyrics_language: LyricsLanguage | None = None

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


class PageProgressListener(Protocol):
    """Hears when a page starts and finishes being read, for example to show page progress."""

    def page_started(self, *, page_number: int) -> None:
        """The page is about to be read."""
        ...

    def page_finished(self, *, page: ReadSheetPage | FailedPage) -> None:
        """The page was read, or could not be read."""
        ...


class IgnorePageProgress:
    """A `PageProgressListener` for callers that show no progress, such as the evaluation."""

    def page_started(self, *, page_number: int) -> None:
        """Do nothing."""
        del page_number  # required by the protocol, not needed here

    def page_finished(self, *, page: ReadSheetPage | FailedPage) -> None:
        """Do nothing."""
        del page  # required by the protocol, not needed here


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetTranscriptionRequest:
    """Everything needed to read one sheet.

    Attributes:
        job_id: Tags the log lines; the evaluation runner passes a fresh id per sheet run.
        pages: The pages to read, at least one, each page number once. `transcribe_whole_sheet`
            needs every page of the sheet; `transcribe_sheet_pages` takes any of them.
        settings: Model, parameters and limits of reading one page.
        budget: The sheet's token budget, asked before and updated after every AI attempt.
        progress: Hears when each page starts and finishes.
        parallel_pages: How many pages may be read at once, at least 1.
        reading_choice: The choice the user confirmed, if the sheet was checked first.
        lyrics_language: The language of the sung words, if known.
    """

    job_id: JobId
    pages: tuple[SheetPage, ...]
    settings: TranscriptionSettings
    budget: SheetBudget
    progress: PageProgressListener = field(default_factory=IgnorePageProgress)
    parallel_pages: int = ONE_PAGE_AT_A_TIME
    reading_choice: ReadingChoice | None = None
    lyrics_language: LyricsLanguage | None = None

    def __post_init__(self) -> None:
        """Require at least one page, unique page numbers and at least one page at once."""
        if len(self.pages) == 0:
            message = "a sheet has at least one page"
            raise InvalidDomainValueError(message)
        page_numbers = [page.page_number for page in self.pages]
        require_unique(field_name="page numbers", values=page_numbers)
        require_at_least(
            field_name="parallel_pages", value=self.parallel_pages, minimum=ONE_PAGE_AT_A_TIME
        )


class SheetReadability(StrEnum):
    """Whether the pages that were read hold music that can be assembled into a score."""

    READABLE = "readable"
    ALL_PAGES_FAILED = "all_pages_failed"
    NO_MUSIC_FOUND = "no_music_found"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageReadingCost:
    """What the AI answer of one page cost when it was made, whether this run made it or not.

    A stored answer keeps the tokens and duration of the call that made it, so a repeated run
    reports what reading the page costs with this setup, while paying nothing.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        input_tokens: Input tokens of the successful attempt.
        output_tokens: Output tokens of the successful attempt, reasoning tokens included.
        call_duration_seconds: How long the successful attempt took; None for answers stored
            before durations were recorded.
        from_stored_result: Whether the answer came from the store instead of a new call.
    """

    page_number: int
    input_tokens: int
    output_tokens: int
    call_duration_seconds: float | None
    from_stored_result: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetTranscriptionResult:
    """What reading the pages of one sheet gave.

    Attributes:
        pages: One result per requested page, in the order requested.
        tokens_used: Tokens of the AI attempts this run made, failed attempts included. Stored
            results cost nothing.
        page_costs: The cost of each page that has an AI answer, stored or new, in page order.
            Failed attempts are not in it; they count in `tokens_used` only. A sheet that was
            read a second time has both costs of each page, first reading first.
    """

    pages: tuple[ReadSheetPage | FailedPage, ...]
    tokens_used: int
    page_costs: tuple[PageReadingCost, ...]


class StoredTranscriptionMissingError(Exception):
    """A page that was read before has no stored AI result for the current request.

    Happens when the model, its parameters, the prompt or the output schema changed since the
    page was read. Reading only stored results never calls the AI, so this is not retried.
    """


def page_failure_reason_for_error(error: PageReadingError) -> PageFailureReason:
    """Name why a page could not be read, as stored on the page and shown in review."""
    match error:
        case TransientLlmError():
            return PageFailureReason.PROVIDER_UNAVAILABLE
        case LlmRefusalError():
            return PageFailureReason.REFUSED
        case LlmRequestRejectedError():
            return PageFailureReason.REQUEST_REJECTED
        case LlmOutputTruncatedError():
            return PageFailureReason.OUTPUT_TRUNCATED
        case InvalidLlmOutputError():
            return PageFailureReason.INVALID_OUTPUT
        case SheetBudgetExceededError():
            return PageFailureReason.BUDGET_EXCEEDED
        case _:
            assert_never(error)


def sheet_readability_of_pages(
    pages: Sequence[MultiStaffPage | FailedPage],
) -> SheetReadability:
    """Say whether the pages can be assembled into a score.

    `all_pages_failed` when no page was read, `no_music_found` when the pages that were read
    hold no measure at all (blank or non-music pages), otherwise `readable`. Assembly needs at
    least one measure, so it runs only on readable sheets.
    """
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    if len(read_pages) == 0:
        return SheetReadability.ALL_PAGES_FAILED
    systems = chain.from_iterable(page.systems for page in read_pages)
    staves = chain.from_iterable(system.staves for system in systems)
    has_music = any(staff.measures for staff in staves)
    return SheetReadability.READABLE if has_music else SheetReadability.NO_MUSIC_FOUND
