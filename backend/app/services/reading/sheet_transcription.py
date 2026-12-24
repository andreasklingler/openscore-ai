"""The transcription service: read every page of one sheet, reusing stored AI results.

Job-independent, so the worker and the evaluation runner share the same reading code (see
"Flow" in docs/spec/modules/evaluation.md and the transcription module in
docs/spec/modules/transcription.md). Per page it looks up a stored result for the exact
request, or runs the transcription stage and stores the new result at once, so a crash never
loses a paid answer. A page that cannot be read becomes a `FailedPage`; one failed page never
ends the sheet. Several pages can be read at once (`app.services.reading.parallel_page_reading`).

The service only reads. The caller finds each page's layout before
(`app.services.reading.page_layout_finding`) and turns the read pages into the score afterwards
(`app.services.reading.sheet_arrangement`).
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import product
from typing import Protocol, assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import (
    ContentHash,
    content_hash_of_bytes,
)
from app.domain.jobs.job import (
    JobId,
    JobPage,
    PageFailureReason,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionAlreadyStoredError,
    TranscriptionCacheKey,
)
from app.domain.parts.reading_choice_application import (
    choice_for_page,
    choice_to_send,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_unique,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.domain.sheet.pages import (
    FailedPage,
    MultiStaffPage,
)
from app.domain.sheet.reading_choice import (
    ReadingChoice,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.domain.sheet.system_selection import (
    SystemToRead,
    systems_to_read,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmClient,
    LlmTokenUsage,
)
from app.llm.calls.errors import (
    InvalidLlmOutputError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    SheetBudgetExceededError,
    TransientLlmError,
)
from app.llm.calls.sheet_budget import (
    SheetBudget,
)
from app.llm.transcription.conversion.reading_format import (
    PageReading,
)
from app.llm.transcription.conversion.system_merge import (
    shows_the_system_asked_for,
)
from app.llm.transcription.lyrics.lyrics_request import (
    SungPage,
)
from app.llm.transcription.marks.marks_merge import (
    marked_output_of_notes_and_marks,
)
from app.llm.transcription.marks.marks_stage import (
    PageMarks,
)
from app.llm.transcription.marks.marks_stored_results import (
    NotesOfPage,
)
from app.llm.transcription.notes.settings import (
    TranscriptionSettings,
)
from app.llm.transcription.notes.stage import (
    PageTranscriptionRequest,
    StoredTranscription,
    run_transcription_stage,
)
from app.llm.transcription.notes.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
    transcription_record_from_result,
    transcription_result_from_record,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)
from app.services.reading.page_lyrics import (
    PageLyricsReader,
    ReadLyrics,
)
from app.services.reading.page_marks import (
    PageMarksReader,
    ReadMarks,
)
from app.services.reading.parallel_page_reading import (
    PageReadingTurns,
    results_of_parallel_readings,
)
from app.services.reading.sheet_arrangement import (
    ReadSheetPage,
    fitting_reading_choice,
)
from app.services.reading.system_reading import (
    joined_provenance,
    joined_transcription,
)
from app.storage.engine.file_store import (
    FileStore,
)
from app.storage.repositories.stored_transcription_repository import (
    StoredTranscriptionRepository,
)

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
class _NotesAnswer:
    """The notes the AI read, whether they were stored before, and the calls not used."""

    result: StoredTranscription
    from_stored_result: bool
    unused_calls: tuple[LlmCallProvenance, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageReading:
    """One page as read, with the cost of its AI answer; a page without an answer has none."""

    page: ReadSheetPage | FailedPage
    cost: PageReadingCost | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _NotesReading:
    """A page whose notes are read, with what the further calls added so far."""

    page: ReadSheetPage
    cost: PageReadingCost
    notes: VoicedPageOutput


@dataclass(frozen=True, slots=True, kw_only=True)
class _PageToRead:
    """One page of a sheet together with what reading it needs."""

    sheet_page: SheetPage
    image_hash: ContentHash
    job_id: JobId
    settings: TranscriptionSettings
    budget: SheetBudget
    reading_choice: ReadingChoice | None
    lyrics_language: LyricsLanguage | None
    only_system: SystemToRead | None = None


def _settings_read_before(settings: TranscriptionSettings) -> tuple[TranscriptionSettings, ...]:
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
        self._marks_reader = PageMarksReader(client=client, session_factory=session_factory)
        self._lyrics_reader = PageLyricsReader(client=client, session_factory=session_factory)

    async def transcribe_whole_sheet(
        self, *, request: SheetTranscriptionRequest
    ) -> SheetTranscriptionResult:
        """Read all pages of a sheet, and again if the confirmed choice does not fit them.

        A choice that was sent but does not fit what was read is dropped, and the pages are read
        again without it, so no staff of the score is left without its notes. The tokens and
        costs of both readings are reported.
        """
        first_reading = await self.transcribe_sheet_pages(request=request)
        sent_choice = choice_to_send(choice=request.reading_choice)
        was_sent = any(
            choice_for_page(choice=sent_choice, page_layout=page.page_layout)
            for page in request.pages
        )
        if not was_sent:
            return first_reading
        fitting_choice = fitting_reading_choice(first_reading.pages, choice=sent_choice)
        if fitting_choice == sent_choice:
            return first_reading
        second_reading = await self.transcribe_sheet_pages(
            request=replace(request, reading_choice=fitting_choice)
        )
        return SheetTranscriptionResult(
            pages=second_reading.pages,
            tokens_used=first_reading.tokens_used + second_reading.tokens_used,
            page_costs=(*first_reading.page_costs, *second_reading.page_costs),
        )

    async def transcribe_sheet_pages(
        self, *, request: SheetTranscriptionRequest
    ) -> SheetTranscriptionResult:
        """Read each of the given pages once.

        Up to `request.parallel_pages` pages are read at once. They start in the order
        requested, except that a page with the same image as a page being read waits for it.

        Steps for each page:
            1. Tell the progress listener that the page starts.
            2. Use the stored result for this exact request, or run the transcription stage
               and store its result.
            3. A page that could not be read becomes a `FailedPage` with the reason.
            4. Tell the progress listener that the page finished.

        The confirmed choice is sent only if it skips a staff, and only with pages whose
        systems all show every staff of the choice.

        Once the budget is used up, every later page that has no stored result fails with
        `budget_exceeded` without a call, while stored results are still used for free. The
        calls running at that moment finish, so the sheet can go over its budget by them: for
        each page read at once, one notes call (one per system when read by system), or its
        marks and lyrics calls.

        A stored result that no longer matches the page schema fails its page with
        `invalid_output`.

        An unexpected error, one that is not a `PageReadingError`, ends the sheet: the pages
        still being read are cancelled and the error is raised.
        """
        counting_budget = _CountingSheetBudget(budget=request.budget)
        page_readings = await self._read_all_pages(
            request=replace(request, budget=counting_budget),
            reading_choice=choice_to_send(choice=request.reading_choice),
        )
        return SheetTranscriptionResult(
            pages=tuple(page_reading.page for page_reading in page_readings),
            tokens_used=counting_budget.tokens_recorded,
            page_costs=tuple(
                page_reading.cost for page_reading in page_readings if page_reading.cost is not None
            ),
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
                lyrics_language=request.lyrics_language,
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
            output: PageReading = stored_result.output
            if settings.read_marks:
                notes_page = NotesOfPage(image_hash=page.image_hash, notes=stored_result.output)
                marks = self._marks_reader.stored_marks(page=notes_page, settings=settings)
                output = _with_marks(notes=stored_result.output, marks=marks)
            read_page = ReadSheetPage(
                page_number=page.page_number, output=output, page_layout=page.page_layout
            )
            if settings.read_lyrics:
                sung_page = SungPage(
                    image_hash=page.image_hash,
                    notes=stored_result.output,
                    lyrics_language=page.lyrics_language,
                )
                lyrics = self._lyrics_reader.stored_lyrics(page=sung_page, settings=settings)
                if lyrics is not None:
                    read_page = replace(read_page, lyrics=lyrics.output)
            read_pages.append(read_page)
        return tuple(read_pages)

    def _find_result_read_before(
        self, *, page: PageImageWithLayout, settings: TranscriptionSettings
    ) -> StoredTranscription | None:
        """Return the result of a page that was read before, or None if there is none.

        A job may have been read with other reading switches, or whole instead of one system at
        a time or the other way round, so those are looked up too.
        """
        for tried_settings, read_by_system in product(
            _settings_read_before(settings), (settings.read_by_system, not settings.read_by_system)
        ):
            stored_result = (
                self._find_system_results(page=page, settings=tried_settings)
                if read_by_system
                else self._find_image_result(page=page, settings=tried_settings)
            )
            if stored_result is not None:
                return stored_result
        return None

    def _find_system_results(
        self, *, page: PageImageWithLayout, settings: TranscriptionSettings
    ) -> StoredTranscription | None:
        """Join the stored results of a page read one system at a time, if all are there."""
        systems = systems_to_read(page.page_layout)
        if systems is None:
            return None
        results: list[StoredTranscription] = []
        for system in systems:
            result = self._find_image_result(
                page=replace(page, only_system=system), settings=settings
            )
            if result is None or not shows_the_system_asked_for(
                output=result.output, system=system
            ):
                return None
            results.append(result)
        return joined_transcription(tuple(results))

    def _find_image_result(
        self, *, page: PageImageWithLayout, settings: TranscriptionSettings
    ) -> StoredTranscription | None:
        """Find the stored result of one image.

        Jobs read before the choice was part of the prompt have their results stored without
        it, and a job may have been read with other reading switches, so those are looked up
        too.
        """
        for tried_settings, reading_choice in product(
            _settings_read_before(settings), dict.fromkeys((page.reading_choice, None))
        ):
            cache_key = multi_staff_cache_key(
                page=replace(page, reading_choice=reading_choice),
                settings=tried_settings,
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
        try:
            notes_answer = await self._notes_of_page(page_to_read)
        except PAGE_READING_ERRORS as error:
            return _PageReading(
                page=_failed_page(page_to_read=page_to_read, error=error), cost=None
            )
        stored_result = notes_answer.result
        from_stored_result = notes_answer.from_stored_result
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
        if notes_answer.unused_calls:
            # They ran at once, so together they took as long as the longest of them.
            cost = _cost_with_call(
                cost=cost,
                provenance=joined_provenance(notes_answer.unused_calls),
                from_stored_result=False,
            )
        notes_reading = _NotesReading(page=read_page, cost=cost, notes=stored_result.output)
        notes_reading = await self._with_marks_and_lyrics_read(
            page_to_read=page_to_read, notes_reading=notes_reading
        )
        return _PageReading(page=notes_reading.page, cost=notes_reading.cost)

    async def _notes_of_page(self, page_to_read: _PageToRead) -> _NotesAnswer:
        """Read the notes of a page, one system at a time where that is set and safe.

        Raises:
            PageReadingError: A call failed, or a stored answer no longer matches the schema or
                the score model.
        """
        systems = None
        if page_to_read.settings.read_by_system:
            systems = systems_to_read(page_to_read.sheet_page.page_layout)
        if systems is None:
            return await self._notes_of_image(page_to_read)
        return await self._notes_of_systems(page_to_read=page_to_read, systems=systems)

    async def _notes_of_systems(
        self, *, page_to_read: _PageToRead, systems: tuple[SystemToRead, ...]
    ) -> _NotesAnswer:
        """Read all systems at once; read the page whole if an answer is not its system.

        A call that fails does not stop the others, which are paid for and stored.
        """
        outcomes = await results_of_parallel_readings(
            [
                self._outcome_of_system(replace(page_to_read, only_system=system))
                for system in systems
            ]
        )
        answers: list[_NotesAnswer] = []
        for outcome in outcomes:
            if not isinstance(outcome, _NotesAnswer):
                raise outcome
            answers.append(outcome)
        results = tuple(answer.result for answer in answers)
        fits = all(
            shows_the_system_asked_for(output=result.output, system=system)
            for system, result in zip(systems, results, strict=True)
        )
        if not fits:
            logger.info(
                "Page read whole: an answer was not its system job_id=%s page_number=%d",
                page_to_read.job_id,
                page_to_read.sheet_page.page_number,
            )
            whole = await self._notes_of_image(page_to_read)
            unused_calls = tuple(
                answer.result.provenance for answer in answers if not answer.from_stored_result
            )
            return replace(whole, unused_calls=unused_calls)
        return _NotesAnswer(
            result=joined_transcription(results),
            from_stored_result=all(answer.from_stored_result for answer in answers),
        )

    async def _outcome_of_system(
        self, page_to_read: _PageToRead
    ) -> _NotesAnswer | PageReadingError:
        try:
            return await self._notes_of_image(page_to_read)
        except PAGE_READING_ERRORS as error:
            return error

    async def _notes_of_image(self, page_to_read: _PageToRead) -> _NotesAnswer:
        """Find the stored answer for exactly this image and request, or ask and store it."""
        cache_key = multi_staff_cache_key(
            page=PageImageWithLayout(
                image_hash=page_to_read.image_hash,
                page_layout=page_to_read.sheet_page.page_layout,
                reading_choice=page_to_read.reading_choice,
                only_system=page_to_read.only_system,
            ),
            settings=page_to_read.settings,
            provider=self._client.provider,
        )
        stored_result = self._find_stored_result(cache_key)
        if stored_result is not None:
            _log_page_outcome(page_to_read=page_to_read, outcome=PageOutcome.STORED_RESULT)
            return _NotesAnswer(result=stored_result, from_stored_result=True)
        stored_result = await self._run_stage(page_to_read)
        self._store_result(cache_key=cache_key, result=stored_result)
        return _NotesAnswer(result=stored_result, from_stored_result=False)

    async def _with_marks_and_lyrics_read(
        self, *, page_to_read: _PageToRead, notes_reading: _NotesReading
    ) -> _NotesReading:
        """Add the marks and the sung words; both need only the notes, so they are read at once."""
        try:
            async with asyncio.TaskGroup() as task_group:
                marks_task = task_group.create_task(
                    self._marks_of_page(page_to_read=page_to_read, notes_reading=notes_reading)
                )
                lyrics_task = task_group.create_task(
                    self._lyrics_of_page(page_to_read=page_to_read, notes_reading=notes_reading)
                )
        except ExceptionGroup as error_group:
            # As in `results_of_parallel_readings`: raise the error itself, not the group.
            raise error_group.exceptions[0] from None
        marks_reading, lyrics_reading = marks_task.result(), lyrics_task.result()
        page = notes_reading.page
        calls: list[LlmCallProvenance] = []
        stored: list[bool] = []
        if marks_reading is not None:
            page = replace(
                page, output=_with_marks(notes=notes_reading.notes, marks=marks_reading.marks)
            )
            calls.append(marks_reading.marks.provenance)
            stored.append(marks_reading.from_stored_result)
        if lyrics_reading is not None:
            page = replace(page, lyrics=lyrics_reading.lyrics.output)
            calls.append(lyrics_reading.lyrics.provenance)
            stored.append(lyrics_reading.from_stored_result)
        if not calls:
            return notes_reading
        # The calls ran at once, so together they took as long as the longer one.
        cost = _cost_with_call(
            cost=notes_reading.cost,
            provenance=joined_provenance(tuple(calls)),
            from_stored_result=all(stored),
        )
        return replace(notes_reading, page=page, cost=cost)

    async def _marks_of_page(
        self, *, page_to_read: _PageToRead, notes_reading: _NotesReading
    ) -> ReadMarks | None:
        """Read the marks if they are wanted; a page whose marks call fails keeps its notes."""
        if not page_to_read.settings.read_marks:
            return None
        return await self._marks_reader.read_marks(
            page=NotesOfPage(image_hash=page_to_read.image_hash, notes=notes_reading.notes),
            request=_page_request(page_to_read),
        )

    async def _lyrics_of_page(
        self, *, page_to_read: _PageToRead, notes_reading: _NotesReading
    ) -> ReadLyrics | None:
        """Read the sung words if wanted; a page whose lyrics call fails keeps its notes."""
        if not page_to_read.settings.read_lyrics:
            return None
        sung_page = SungPage(
            image_hash=page_to_read.image_hash,
            notes=notes_reading.notes,
            lyrics_language=page_to_read.lyrics_language,
        )
        return await self._lyrics_reader.read_lyrics(
            page=sung_page, request=_page_request(page_to_read)
        )

    async def _run_stage(self, page_to_read: _PageToRead) -> StoredTranscription:
        """Read the page with the AI, with the stage's retries and budget checks."""
        stored_result = await run_transcription_stage(
            request=_page_request(page_to_read), client=self._client
        )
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


def _page_request(page_to_read: _PageToRead) -> PageTranscriptionRequest:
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


def _with_marks(*, notes: VoicedPageOutput, marks: PageMarks | None) -> PageReading:
    if marks is None:
        return notes
    return marked_output_of_notes_and_marks(notes=notes, marks=marks.output)


def _cost_with_call(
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
