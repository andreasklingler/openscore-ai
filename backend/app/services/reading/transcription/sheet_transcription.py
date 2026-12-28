"""The transcription service: read every page of one sheet, reusing stored AI results.

Job-independent, so the worker and the evaluation runner share the same reading code (see
"Flow" in docs/spec/modules/evaluation.md and the transcription module in
docs/spec/modules/transcription.md). Per page it looks up a stored result for the exact
request, or runs the transcription stage and stores the new result at once, so a crash never
loses a paid answer. A page that cannot be read becomes a `FailedPage`; one failed page never
ends the sheet. Several pages can be read at once
(`app.services.reading.pages.parallel_page_reading`).

The service only reads. The caller finds each page's layout before
(`app.services.reading.pages.page_layout_finding`) and turns the read pages into the score
afterwards (`app.services.reading.arrangement.sheet_arrangement`).
"""

import asyncio
import logging
from dataclasses import dataclass, replace

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.parts.assignment.reading_choice_application import choice_for_page, choice_to_send
from app.domain.sheet.reading_choice import ReadingChoice
from app.llm.calls.call_provenance import LlmCallProvenance
from app.llm.calls.client import LlmClient, LlmTokenUsage
from app.llm.calls.sheet_budget import SheetBudget
from app.llm.transcription.lyrics.lyrics_request import SungPage
from app.llm.transcription.marks.marks_stored_results import NotesOfPage
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.services.reading.arrangement.sheet_arrangement import ReadSheetPage, fitting_reading_choice
from app.services.reading.pages.page_lyrics import PageLyricsReader, ReadLyrics
from app.services.reading.pages.page_marks import PageMarksReader, ReadMarks
from app.services.reading.pages.parallel_page_reading import (
    PageReadingTurns,
    results_of_parallel_readings,
)
from app.services.reading.pages.system_reading import joined_provenance
from app.services.reading.transcription.page_notes import PageNotesReader
from app.services.reading.transcription.page_to_read import (
    NotesReading,
    PageToRead,
    PageWithCost,
    cost_with_call,
    failed_page,
    page_reading_cost,
    page_request,
    with_marks,
)
from app.services.reading.transcription.stored_page_results import StoredPageResults
from app.services.reading.transcription.transcription_types import (
    PAGE_READING_ERRORS,
    PageProgressListener,
    SheetTranscriptionRequest,
    SheetTranscriptionResult,
    StoredPageImage,
)

logger = logging.getLogger(__name__)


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


def _with_further_readings(
    *,
    notes_reading: NotesReading,
    marks_reading: ReadMarks | None,
    lyrics_reading: ReadLyrics | None,
) -> NotesReading:
    """Put the marks and words on the page, and add what their calls cost."""
    page = notes_reading.page
    answers: list[_FurtherAnswer] = []
    if marks_reading is not None:
        page = replace(
            page, output=with_marks(notes=notes_reading.notes, marks=marks_reading.marks)
        )
        answers.append(
            _FurtherAnswer(
                provenance=marks_reading.marks.provenance,
                from_stored_result=marks_reading.from_stored_result,
            )
        )
    if lyrics_reading is not None:
        page = replace(page, lyrics=lyrics_reading.lyrics.output)
        answers.append(
            _FurtherAnswer(
                provenance=lyrics_reading.lyrics.provenance,
                from_stored_result=lyrics_reading.from_stored_result,
            )
        )
    if not answers:
        return notes_reading
    # The calls ran at once, so together they took as long as the longer one.
    cost = cost_with_call(
        cost=notes_reading.cost,
        provenance=joined_provenance(tuple(answer.provenance for answer in answers)),
        from_stored_result=all(answer.from_stored_result for answer in answers),
    )
    return replace(notes_reading, page=page, cost=cost)


@dataclass(frozen=True, slots=True, kw_only=True)
class _FurtherAnswer:
    """The call behind the marks or the words of a page."""

    provenance: LlmCallProvenance
    from_stored_result: bool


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
        self._stored_results = StoredPageResults(client=client, session_factory=session_factory)
        self._notes_reader = PageNotesReader(client=client, stored_results=self._stored_results)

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
    ) -> tuple[PageWithCost, ...]:
        """Read every page of the request with the given choice, several at once."""
        sheet_reading = _SheetReading(
            turns=PageReadingTurns(parallel_pages=request.parallel_pages),
            progress=request.progress,
        )
        pages_to_read = [
            PageToRead(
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

        See `StoredPageResults.read_pages`, which this passes on to.
        """
        return self._stored_results.read_pages(
            pages=pages, settings=settings, reading_choice=reading_choice
        )

    async def _read_page_in_turn(
        self, *, page_to_read: PageToRead, sheet_reading: _SheetReading
    ) -> PageWithCost:
        """Wait for the page's turn, then read it and tell the listener when it starts and ends."""
        async with sheet_reading.turns.turn_for_image(page_to_read.image_hash):
            page_number = page_to_read.sheet_page.page_number
            sheet_reading.progress.page_started(page_number=page_number)
            page_reading = await self._read_page(page_to_read)
            sheet_reading.progress.page_finished(page=page_reading.page)
        return page_reading

    async def _read_page(self, page_to_read: PageToRead) -> PageWithCost:
        """Read one page from the stored results or with the AI."""
        sheet_page = page_to_read.sheet_page
        try:
            notes_answer = await self._notes_reader.notes_of_page(page_to_read)
        except PAGE_READING_ERRORS as error:
            return PageWithCost(page=failed_page(page_to_read=page_to_read, error=error), cost=None)
        stored_result = notes_answer.result
        from_stored_result = notes_answer.from_stored_result
        read_page = ReadSheetPage(
            page_number=sheet_page.page_number,
            output=stored_result.output,
            page_layout=sheet_page.page_layout,
        )
        cost = page_reading_cost(
            page_number=sheet_page.page_number,
            result=stored_result,
            from_stored_result=from_stored_result,
        )
        if notes_answer.unused_calls:
            # They ran at once, so together they took as long as the longest of them.
            cost = cost_with_call(
                cost=cost,
                provenance=joined_provenance(notes_answer.unused_calls),
                from_stored_result=False,
            )
        notes_reading = NotesReading(page=read_page, cost=cost, notes=stored_result.output)
        notes_reading = await self._with_marks_and_lyrics_read(
            page_to_read=page_to_read, notes_reading=notes_reading
        )
        return PageWithCost(page=notes_reading.page, cost=notes_reading.cost)

    async def _with_marks_and_lyrics_read(
        self, *, page_to_read: PageToRead, notes_reading: NotesReading
    ) -> NotesReading:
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
        return _with_further_readings(
            notes_reading=notes_reading,
            marks_reading=marks_reading,
            lyrics_reading=lyrics_reading,
        )

    async def _marks_of_page(
        self, *, page_to_read: PageToRead, notes_reading: NotesReading
    ) -> ReadMarks | None:
        """Read the marks if they are wanted; a page whose marks call fails keeps its notes."""
        if not page_to_read.settings.read_marks:
            return None
        return await self._marks_reader.read_marks(
            page=NotesOfPage(image_hash=page_to_read.image_hash, notes=notes_reading.notes),
            request=page_request(page_to_read),
        )

    async def _lyrics_of_page(
        self, *, page_to_read: PageToRead, notes_reading: NotesReading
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
            page=sung_page, request=page_request(page_to_read)
        )
