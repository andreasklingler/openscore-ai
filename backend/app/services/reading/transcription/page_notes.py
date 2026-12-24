"""Read the notes of one page, from a stored answer or with the AI."""

import logging
from dataclasses import replace

from app.domain.sheet.system_selection import SystemToRead, systems_to_read
from app.llm.calls.client import LlmClient
from app.llm.transcription.conversion.system_merge import shows_the_system_asked_for
from app.llm.transcription.notes.stage import StoredTranscription, run_transcription_stage
from app.llm.transcription.notes.stored_results import PageImageWithLayout, multi_staff_cache_key
from app.services.reading.pages.parallel_page_reading import results_of_parallel_readings
from app.services.reading.pages.system_reading import joined_transcription
from app.services.reading.transcription.page_to_read import (
    NotesAnswer,
    PageToRead,
    log_page_outcome,
    page_request,
)
from app.services.reading.transcription.stored_page_results import StoredPageResults
from app.services.reading.transcription.transcription_types import (
    PAGE_READING_ERRORS,
    PageOutcome,
    PageReadingError,
)

logger = logging.getLogger(__name__)


class PageNotesReader:
    """Reads the notes of one page: from a stored answer, or with the AI."""

    def __init__(self, *, client: LlmClient, stored_results: StoredPageResults) -> None:
        """Read with `client` and keep every new answer in `stored_results`."""
        self._client = client
        self._stored_results = stored_results

    async def notes_of_page(self, page_to_read: PageToRead) -> NotesAnswer:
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
        self, *, page_to_read: PageToRead, systems: tuple[SystemToRead, ...]
    ) -> NotesAnswer:
        """Read all systems at once; read the page whole if an answer is not its system.

        A call that fails does not stop the others, which are paid for and stored.
        """
        outcomes = await results_of_parallel_readings(
            [
                self._outcome_of_system(replace(page_to_read, only_system=system))
                for system in systems
            ]
        )
        answers: list[NotesAnswer] = []
        for outcome in outcomes:
            if not isinstance(outcome, NotesAnswer):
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
        return NotesAnswer(
            result=joined_transcription(results),
            from_stored_result=all(answer.from_stored_result for answer in answers),
        )

    async def _outcome_of_system(self, page_to_read: PageToRead) -> NotesAnswer | PageReadingError:
        try:
            return await self._notes_of_image(page_to_read)
        except PAGE_READING_ERRORS as error:
            return error

    async def _notes_of_image(self, page_to_read: PageToRead) -> NotesAnswer:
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
        stored_result = self._stored_results.find_stored_result(cache_key)
        if stored_result is not None:
            log_page_outcome(page_to_read=page_to_read, outcome=PageOutcome.STORED_RESULT)
            return NotesAnswer(result=stored_result, from_stored_result=True)
        stored_result = await self._run_stage(page_to_read)
        self._stored_results.store_result(cache_key=cache_key, result=stored_result)
        return NotesAnswer(result=stored_result, from_stored_result=False)

    async def _run_stage(self, page_to_read: PageToRead) -> StoredTranscription:
        """Read the page with the AI, with the stage's retries and budget checks."""
        stored_result = await run_transcription_stage(
            request=page_request(page_to_read), client=self._client
        )
        log_page_outcome(page_to_read=page_to_read, outcome=PageOutcome.NEW_RESULT)
        return stored_result
