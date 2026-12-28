"""The stored AI results of pages: finding them, joining them and keeping new ones."""

import logging
from dataclasses import replace
from itertools import product

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.stored_transcriptions import (
    TranscriptionAlreadyStoredError,
    TranscriptionCacheKey,
)
from app.domain.parts.assignment.reading_choice_application import choice_for_page
from app.domain.sheet.reading_choice import ReadingChoice
from app.domain.sheet.system_selection import systems_to_read
from app.llm.calls.client import LlmClient
from app.llm.transcription.conversion.reading_format import PageReading
from app.llm.transcription.conversion.system_merge import shows_the_system_asked_for
from app.llm.transcription.lyrics.lyrics_request import SungPage
from app.llm.transcription.marks.marks_stored_results import NotesOfPage
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.llm.transcription.notes.stage import StoredTranscription
from app.llm.transcription.notes.stored_results import (
    PageImageWithLayout,
    multi_staff_cache_key,
    transcription_record_from_result,
    transcription_result_from_record,
)
from app.services.reading.arrangement.sheet_arrangement import ReadSheetPage
from app.services.reading.pages.page_lyrics import PageLyricsReader
from app.services.reading.pages.page_marks import PageMarksReader
from app.services.reading.pages.system_reading import joined_transcription
from app.services.reading.transcription.page_to_read import settings_read_before, with_marks
from app.services.reading.transcription.transcription_types import (
    StoredPageImage,
    StoredTranscriptionMissingError,
)
from app.storage.repositories.stored_transcription_repository import StoredTranscriptionRepository

logger = logging.getLogger(__name__)


class StoredPageResults:
    """The stored AI results of pages, found and kept without calling the AI."""

    def __init__(self, *, client: LlmClient, session_factory: sessionmaker[Session]) -> None:
        """Find and store results of `client`'s provider through `session_factory`."""
        self._provider = client.provider
        # Its own readers: they are only asked for stored answers here and hold no state.
        self._session_factory = session_factory
        self._marks_reader = PageMarksReader(client=client, session_factory=session_factory)
        self._lyrics_reader = PageLyricsReader(client=client, session_factory=session_factory)

    def read_pages(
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
        return tuple(
            self._read_page(page=page, settings=settings, reading_choice=reading_choice)
            for page in pages
        )

    def _read_page(
        self,
        *,
        page: StoredPageImage,
        settings: TranscriptionSettings,
        reading_choice: ReadingChoice | None,
    ) -> ReadSheetPage:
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
            output=self._output_with_marks(
                page=page, stored_result=stored_result, settings=settings
            ),
            page_layout=page.page_layout,
        )
        if not settings.read_lyrics:
            return read_page
        sung_page = SungPage(
            image_hash=page.image_hash,
            notes=stored_result.output,
            lyrics_language=page.lyrics_language,
        )
        return self._with_stored_lyrics(read_page=read_page, page=sung_page, settings=settings)

    def _output_with_marks(
        self,
        *,
        page: StoredPageImage,
        stored_result: StoredTranscription,
        settings: TranscriptionSettings,
    ) -> PageReading:
        if not settings.read_marks:
            return stored_result.output
        notes_page = NotesOfPage(image_hash=page.image_hash, notes=stored_result.output)
        marks = self._marks_reader.stored_marks(page=notes_page, settings=settings)
        return with_marks(notes=stored_result.output, marks=marks)

    def _with_stored_lyrics(
        self, *, read_page: ReadSheetPage, page: SungPage, settings: TranscriptionSettings
    ) -> ReadSheetPage:
        lyrics = self._lyrics_reader.stored_lyrics(page=page, settings=settings)
        if lyrics is None:
            return read_page
        return replace(read_page, lyrics=lyrics.output)

    def _find_result_read_before(
        self, *, page: PageImageWithLayout, settings: TranscriptionSettings
    ) -> StoredTranscription | None:
        """Return the result of a page that was read before, or None if there is none.

        A job may have been read with other reading switches, or whole instead of one system at
        a time or the other way round, so those are looked up too.
        """
        for tried_settings, read_by_system in product(
            settings_read_before(settings), (settings.read_by_system, not settings.read_by_system)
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
            settings_read_before(settings), dict.fromkeys((page.reading_choice, None))
        ):
            cache_key = multi_staff_cache_key(
                page=replace(page, reading_choice=reading_choice),
                settings=tried_settings,
                provider=self._provider,
            )
            stored_result = self.find_stored_result(cache_key)
            if stored_result is not None:
                return stored_result
        return None

    def find_stored_result(self, cache_key: TranscriptionCacheKey) -> StoredTranscription | None:
        """Return the stored result for exactly this request, or None if there is none."""
        with self._session_factory() as session:
            record = StoredTranscriptionRepository(session=session).find_transcription(cache_key)
        if record is None:
            return None
        return transcription_result_from_record(record=record)

    def store_result(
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
