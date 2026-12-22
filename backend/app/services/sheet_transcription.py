"""The transcription service: read every page of one sheet, reusing stored AI results.

Job-independent, so the worker and the evaluation runner share the same reading code (see
"Flow" in docs/spec/modules/evaluation.md and the transcription module in
docs/spec/modules/transcription.md). Per page it looks up a stored result for the exact
request, or runs the transcription stage and stores the new result at once, so a crash never
loses a paid answer. A page that cannot be read becomes a `FailedPage`; one failed page never
ends the sheet. Several pages can be read at once (`app.services.parallel_page_reading`). When
all pages are read, the staves of the sheet are assigned to parts and the pages converted
(`app.services.sheet_arrangement`).

The caller finds each page's layout before (`app.services.page_layout_finding`) and assembles the
pages with `assemble_score_from_voiced_pages` after checking the sheet's readability.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Protocol, assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.content_hash import ContentHash, content_hash_of_bytes
from app.domain.jobs import JobId, JobPage, PageFailureReason
from app.domain.layout import PageLayout
from app.domain.pages import FailedPage, MultiStaffPage
from app.domain.part_assignment import PartAssignment
from app.domain.reading_choice import ReadingChoice
from app.domain.reading_choice_application import (
    choice_for_page,
    choice_for_reading,
    choice_to_send,
)
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.stored_transcriptions import TranscriptionAlreadyStoredError, TranscriptionCacheKey
from app.domain.validation import InvalidDomainValueError, require_at_least, require_unique
from app.llm.client import LlmClient, LlmTokenUsage
from app.llm.errors import (
    InvalidLlmOutputError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.transcription.settings import TranscriptionSettings
from app.llm.transcription.sheet_budget import SheetBudget
from app.llm.transcription.stage import (
    PageTranscriptionRequest,
    StoredTranscription,
    run_transcription_stage,
)
from app.llm.transcription.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
    transcription_record_from_result,
    transcription_result_from_record,
)
from app.services.parallel_page_reading import PageReadingTurns, results_of_parallel_readings
from app.services.sheet_arrangement import (
    ReadSheetPage,
    SheetKnowledge,
    converted_pages,
    part_assignment_for_pages,
)
from app.storage.file_store import FileStore
from app.storage.stored_transcription_repository import StoredTranscriptionRepository

logger = logging.getLogger(__name__)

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
    """

    page_number: int
    image_hash: ContentHash
    page_layout: PageLayout | None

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
        pages: Every page of the sheet, at least one, each page number once.
        settings: Model, parameters and limits of reading one page.
        budget: The sheet's token budget, asked before and updated after every AI attempt.
        progress: Hears when each page starts and finishes.
        parallel_pages: How many pages may be read at once, at least 1.
        knowledge: The sheet's survey and confirmed choice; they split, skip and name the
            parts.
        rereads_unfitting_choice: Whether the pages are read again without the choice when it
            turns out not to fit them. Off when only some pages of the sheet are read.
    """

    job_id: JobId
    pages: tuple[SheetPage, ...]
    settings: TranscriptionSettings
    budget: SheetBudget
    progress: PageProgressListener = field(default_factory=IgnorePageProgress)
    parallel_pages: int = ONE_PAGE_AT_A_TIME
    knowledge: SheetKnowledge = field(default_factory=SheetKnowledge)
    rereads_unfitting_choice: bool = True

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
    """What reading one sheet gave.

    Attributes:
        pages: One result per requested page, in the order requested, with ids naming the
            parts of `part_assignment`.
        read_pages: The same pages as read, before they were converted.
        part_assignment: The parts of these pages and the part of every staff on them.
        tokens_used: Tokens of the AI attempts this run made, failed attempts included. Stored
            results cost nothing.
        readability: Whether the pages can be assembled; check it before assembly.
        page_costs: The cost of each page that has an AI answer, stored or new, in page order.
            Failed attempts are not in it; they count in `tokens_used` only.
    """

    pages: tuple[MultiStaffPage | FailedPage, ...]
    read_pages: tuple[ReadSheetPage | FailedPage, ...]
    part_assignment: PartAssignment
    tokens_used: int
    readability: SheetReadability
    page_costs: tuple[PageReadingCost, ...]


class StoredTranscriptionMissingError(Exception):
    """A page that was read before has no stored AI result for the current request.

    Happens when the model, its parameters, the prompt or the output schema changed since the
    page was read. Reading only stored results never calls the AI, so this is not retried.
    """


class _CountingSheetBudget:
    """A `SheetBudget` that passes everything on and counts the tokens recorded through it."""

    def __init__(self, *, budget: SheetBudget) -> None:
        """Count the tokens recorded in `budget` from now on."""
        self._budget = budget
        self.tokens_recorded = 0

    def has_tokens_left(self) -> bool:
        """Ask the wrapped budget."""
        return self._budget.has_tokens_left()

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Count the tokens, then record them in the wrapped budget."""
        self.tokens_recorded += usage.input_tokens + usage.output_tokens
        self._budget.record_usage(usage=usage)


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageReading:
    """One page as read, with the cost of its AI answer; a page without an answer has none."""

    page: ReadSheetPage | FailedPage
    cost: PageReadingCost | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageToRead:
    """One page of a sheet together with what reading it needs."""

    sheet_page: SheetPage
    image_hash: ContentHash
    job_id: JobId
    settings: TranscriptionSettings
    budget: SheetBudget
    reading_choice: ReadingChoice | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _SheetReading:
    """What the pages of one sheet share while they are read."""

    turns: PageReadingTurns
    progress: PageProgressListener


class SheetTranscriptionService:
    """Reads the pages of sheets, each in its own AI call, and keeps the AI results."""

    def __init__(self, *, client: LlmClient, session_factory: sessionmaker[Session]) -> None:
        """Read with `client`; find and store AI results through sessions from `session_factory`.

        Each new result is committed in its own transaction right after the call, so it is kept
        whatever happens to the rest of the sheet.
        """
        self._client = client
        self._session_factory = session_factory

    async def transcribe_sheet_pages(
        self, *, request: SheetTranscriptionRequest
    ) -> SheetTranscriptionResult:
        """Read the sheet's pages and say whether they can be assembled.

        Up to `request.parallel_pages` pages are read at once. They start in the order
        requested, except that a page with the same image as a page being read waits for it.

        Steps for each page:
            1. Tell the progress listener that the page starts.
            2. Use the stored result for this exact request, or run the transcription stage
               and store its result.
            3. A page that could not be read becomes a `FailedPage` with the reason.
            4. Tell the progress listener that the page finished.

        The confirmed choice is sent only if it skips a staff, and only with pages whose
        systems all show every staff of the choice. Then the staves
        of all read pages are assigned to parts and the pages converted. A choice that was sent
        but does not fit what was read is dropped, and the pages are
        read again without it, so no staff of the score is left without its notes.

        Once the budget is used up, every later page that has no stored result fails with
        `budget_exceeded` without a call, while stored results are still used for free. The
        calls running at that moment finish, so the sheet can go over its budget by up to
        `request.parallel_pages` calls.

        A stored result that no longer matches the page schema fails its page with
        `invalid_output`.

        An unexpected error, one that is not a `PageReadingError`, ends the sheet: the pages
        still being read are cancelled and the error is raised.
        """
        counting_budget = _CountingSheetBudget(budget=request.budget)
        sent_choice = choice_to_send(choice=request.knowledge.choice)
        page_readings = await self._read_all_pages(
            request=replace(request, budget=counting_budget), reading_choice=sent_choice
        )
        read_pages = tuple(page_reading.page for page_reading in page_readings)
        part_assignment = part_assignment_for_pages(read_pages, knowledge=request.knowledge)
        choice_to_read_with = choice_for_reading(
            choice=sent_choice, part_assignment=part_assignment
        )
        earlier_readings: tuple[_PageReading, ...] = ()
        was_sent = any(
            choice_for_page(choice=sent_choice, page_layout=page.page_layout)
            for page in request.pages
        )
        if request.rereads_unfitting_choice and was_sent and choice_to_read_with != sent_choice:
            earlier_readings = page_readings
            page_readings = await self._read_all_pages(
                request=replace(request, budget=counting_budget),
                reading_choice=choice_to_read_with,
            )
            read_pages = tuple(page_reading.page for page_reading in page_readings)
            part_assignment = part_assignment_for_pages(read_pages, knowledge=request.knowledge)
        pages = converted_pages(pages=read_pages, part_assignment=part_assignment)
        page_costs = [
            page_reading.cost
            for page_reading in (*earlier_readings, *page_readings)
            if page_reading.cost is not None
        ]
        return SheetTranscriptionResult(
            pages=pages,
            read_pages=read_pages,
            part_assignment=part_assignment,
            tokens_used=counting_budget.tokens_recorded,
            readability=sheet_readability_of_pages(pages),
            page_costs=tuple(page_costs),
        )

    async def _read_all_pages(
        self, *, request: SheetTranscriptionRequest, reading_choice: ReadingChoice | None
    ) -> tuple[_PageReading, ...]:
        """Read every page of the request with the given choice, several at once."""
        sheet_reading = _SheetReading(
            turns=PageReadingTurns(parallel_pages=request.parallel_pages),
            progress=request.progress,
        )
        pages_to_read = [
            _PageToRead(
                sheet_page=sheet_page,
                image_hash=content_hash_of_bytes(sheet_page.png_bytes),
                job_id=request.job_id,
                settings=request.settings,
                budget=request.budget,
                reading_choice=choice_for_page(
                    choice=reading_choice, page_layout=sheet_page.page_layout
                ),
            )
            for sheet_page in request.pages
        ]
        return await results_of_parallel_readings(
            [
                self._read_page_in_turn(page_to_read=page_to_read, sheet_reading=sheet_reading)
                for page_to_read in pages_to_read
            ]
        )

    def transcribed_pages_from_stored_results(
        self,
        *,
        pages: tuple[StoredPageImage, ...],
        settings: TranscriptionSettings,
        reading_choice: ReadingChoice | None = None,
    ) -> tuple[ReadSheetPage, ...]:
        """Load the stored AI results of pages that were read before, never calling the AI.

        A page retry assembles the other pages of the sheet from these, so they cost nothing
        and come out exactly as they were read.

        Args:
            pages: Pages that were read before, in the order to return them.
            settings: The model and parameters the pages were read with.
            reading_choice: The confirmed choice the pages were read with, if any.

        Raises:
            StoredTranscriptionMissingError: If a page has no stored result for the request.
            InvalidLlmOutputError: If a stored result no longer matches the page schema.
        """
        read_pages: list[ReadSheetPage] = []
        for page in pages:
            page_with_layout = PageImageWithLayout(
                image_hash=page.image_hash,
                page_layout=page.page_layout,
                reading_choice=choice_for_page(choice=reading_choice, page_layout=page.page_layout),
            )
            stored_result = self._find_result_read_before(page=page_with_layout, settings=settings)
            if stored_result is None:
                message = f"page {page.page_number} has no stored AI result for the request"
                raise StoredTranscriptionMissingError(message)
            read_page = ReadSheetPage(
                page_number=page.page_number,
                output=stored_result.output,
                page_layout=page.page_layout,
            )
            read_pages.append(read_page)
        return tuple(read_pages)

    def _find_result_read_before(
        self, *, page: PageImageWithLayout, settings: TranscriptionSettings
    ) -> StoredTranscription | None:
        """Return the result of a page that was read before, or None if there is none.

        Jobs read before the choice was part of the prompt have their results stored without
        it, so those are looked up too.
        """
        for reading_choice in dict.fromkeys((page.reading_choice, None)):
            cache_key = multi_staff_cache_key(
                page=replace(page, reading_choice=reading_choice),
                settings=settings,
                provider=self._client.provider,
            )
            stored_result = self._find_stored_result(cache_key)
            if stored_result is not None:
                return stored_result
        return None

    async def _read_page_in_turn(
        self, *, page_to_read: _PageToRead, sheet_reading: _SheetReading
    ) -> _PageReading:
        """Wait for the page's turn, then read it and tell the listener when it starts and ends."""
        async with sheet_reading.turns.turn_for_image(page_to_read.image_hash):
            page_number = page_to_read.sheet_page.page_number
            sheet_reading.progress.page_started(page_number=page_number)
            page_reading = await self._read_page(page_to_read)
            sheet_reading.progress.page_finished(page=page_reading.page)
        return page_reading

    async def _read_page(self, page_to_read: _PageToRead) -> _PageReading:
        """Read one page from the stored results or with the AI."""
        sheet_page = page_to_read.sheet_page
        cache_key = multi_staff_cache_key(
            page=PageImageWithLayout(
                image_hash=page_to_read.image_hash,
                page_layout=sheet_page.page_layout,
                reading_choice=page_to_read.reading_choice,
            ),
            settings=page_to_read.settings,
            provider=self._client.provider,
        )
        try:
            stored_result = self._find_stored_result(cache_key)
        except InvalidLlmOutputError as error:
            # A stored answer that no longer matches the schema or the score model fails only its
            # page.
            return _PageReading(
                page=_failed_page(page_to_read=page_to_read, error=error), cost=None
            )
        from_stored_result = stored_result is not None
        if stored_result is None:
            try:
                stored_result = await self._run_stage(page_to_read)
            except PAGE_READING_ERRORS as error:
                failed_page = _failed_page(page_to_read=page_to_read, error=error)
                return _PageReading(page=failed_page, cost=None)
            self._store_result(cache_key=cache_key, result=stored_result)
        else:
            _log_page_outcome(page_to_read=page_to_read, outcome=PageOutcome.STORED_RESULT)
        read_page = ReadSheetPage(
            page_number=sheet_page.page_number,
            output=stored_result.output,
            page_layout=sheet_page.page_layout,
        )
        cost = _page_reading_cost(
            page_number=sheet_page.page_number,
            result=stored_result,
            from_stored_result=from_stored_result,
        )
        return _PageReading(page=read_page, cost=cost)

    async def _run_stage(self, page_to_read: _PageToRead) -> StoredTranscription:
        """Read the page with the AI, with the stage's retries and budget checks."""
        page_request = PageTranscriptionRequest(
            job_id=page_to_read.job_id,
            page_number=page_to_read.sheet_page.page_number,
            page_image_png=page_to_read.sheet_page.png_bytes,
            settings=page_to_read.settings,
            budget=page_to_read.budget,
            page_layout=page_to_read.sheet_page.page_layout,
            reading_choice=page_to_read.reading_choice,
        )
        stored_result = await run_transcription_stage(request=page_request, client=self._client)
        _log_page_outcome(page_to_read=page_to_read, outcome=PageOutcome.NEW_RESULT)
        return stored_result

    def _find_stored_result(self, cache_key: TranscriptionCacheKey) -> StoredTranscription | None:
        """Return the stored result for exactly this request, or None if there is none."""
        with self._session_factory() as session:
            record = StoredTranscriptionRepository(session=session).find_transcription(cache_key)
        if record is None:
            return None
        return transcription_result_from_record(record=record)

    def _store_result(
        self, *, cache_key: TranscriptionCacheKey, result: StoredTranscription
    ) -> None:
        """Store a new result in its own committed transaction.

        If another run (for example the evaluation runner next to the worker) stored a result
        under the same key first, that one is kept: both answer the same request.
        """
        record = transcription_record_from_result(cache_key=cache_key, result=result)
        with self._session_factory() as session:
            try:
                StoredTranscriptionRepository(session=session).save_transcription(record)
            except TranscriptionAlreadyStoredError:
                session.rollback()
                logger.info("Another run stored this transcription first; it is kept")
                return
            session.commit()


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
    staves = [staff for page in read_pages for system in page.systems for staff in system.staves]
    if all(len(staff.measures) == 0 for staff in staves):
        return SheetReadability.NO_MUSIC_FOUND
    return SheetReadability.READABLE


def _page_reading_cost(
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


def _failed_page(*, page_to_read: _PageToRead, error: PageReadingError) -> FailedPage:
    """Record why the page could not be read. Only the reason is logged, never the message."""
    reason = page_failure_reason_for_error(error)
    logger.info(
        "Page failed job_id=%s page_number=%d reason=%s",
        page_to_read.job_id,
        page_to_read.sheet_page.page_number,
        reason,
    )
    return FailedPage(page_number=page_to_read.sheet_page.page_number, reason=reason)


def _log_page_outcome(*, page_to_read: _PageToRead, outcome: PageOutcome) -> None:
    """Log job, page and how the page was read; never the page's contents."""
    logger.info(
        "Page read job_id=%s page_number=%d outcome=%s",
        page_to_read.job_id,
        page_to_read.sheet_page.page_number,
        outcome,
    )
