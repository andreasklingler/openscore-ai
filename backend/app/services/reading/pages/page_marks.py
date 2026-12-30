"""Read and keep the marks of pages whose notes were already read.

The second AI call of a reading with marks. A page whose marks call fails keeps its notes and
stores nothing, so the next reading asks again.
"""

import logging
from dataclasses import dataclass, replace

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.stored_transcriptions import (
    TranscriptionAlreadyStoredError,
    TranscriptionCacheKey,
)
from app.llm.calls.client import LlmClient
from app.llm.calls.errors import InvalidLlmOutputError, LlmCallError, SheetBudgetExceededError
from app.llm.transcription.marks.marks_stage import PageMarks, run_marks_stage
from app.llm.transcription.marks.marks_stored_results import (
    NotesOfPage,
    marks_cache_key,
    marks_from_record,
    record_from_marks,
)
from app.llm.transcription.notes.page_request import PageTranscriptionRequest
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.storage.repositories.stored_transcription_repository import StoredTranscriptionRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadMarks:
    """The marks of a page, and whether they came from the store instead of a new call."""

    marks: PageMarks
    from_stored_result: bool


class PageMarksReader:
    """Finds the stored marks of a page, or reads them with the AI and stores them."""

    def __init__(self, *, client: LlmClient, session_factory: sessionmaker[Session]) -> None:
        """Read with `client`; find and store answers through `session_factory`."""
        self._client = client
        self._session_factory = session_factory

    def stored_marks(
        self, *, page: NotesOfPage, settings: TranscriptionSettings
    ) -> PageMarks | None:
        """Return the usable marks stored for exactly these notes, or None. Never calls the AI.

        A page may have been read in the other answer format, so that one is looked up too.
        """
        for short_format in (settings.short_marks_and_lyrics, not settings.short_marks_and_lyrics):
            tried_settings = replace(settings, short_marks_and_lyrics=short_format)
            stored = self._usable_marks(self._cache_key(page=page, settings=tried_settings))
            if stored is not None:
                return stored
        return None

    def _usable_marks(self, cache_key: TranscriptionCacheKey) -> PageMarks | None:
        try:
            return self._find(cache_key)
        except InvalidLlmOutputError:
            logger.warning("Stored marks no longer match the schema and are not used")
            return None

    async def read_marks(
        self, *, page: NotesOfPage, request: PageTranscriptionRequest
    ) -> ReadMarks | None:
        """Return the marks of the page, or None if they could not be read.

        A stored answer that no longer matches the schema counts as not stored, so the marks are
        read again.
        """
        cache_key = self._cache_key(page=page, settings=request.settings)
        stored = self._usable_marks(cache_key)
        if stored is not None:
            return ReadMarks(marks=stored, from_stored_result=True)
        try:
            marks = await run_marks_stage(request=request, notes=page.notes, client=self._client)
        except (LlmCallError, InvalidLlmOutputError, SheetBudgetExceededError) as error:
            logger.warning(
                "Marks not read job_id=%s page_number=%d error=%s",
                request.job_id,
                request.page_number,
                type(error).__name__,
            )
            return None
        self._store(cache_key=cache_key, marks=marks)
        return ReadMarks(marks=marks, from_stored_result=False)

    def _cache_key(
        self, *, page: NotesOfPage, settings: TranscriptionSettings
    ) -> TranscriptionCacheKey:
        return marks_cache_key(page=page, settings=settings, provider=self._client.provider)

    def _find(self, cache_key: TranscriptionCacheKey) -> PageMarks | None:
        with self._session_factory() as session:
            record = StoredTranscriptionRepository(session=session).find_transcription(cache_key)
        if record is None:
            return None
        return marks_from_record(record=record)

    def _store(self, *, cache_key: TranscriptionCacheKey, marks: PageMarks) -> None:
        record = record_from_marks(cache_key=cache_key, marks=marks)
        with self._session_factory() as session:
            try:
                StoredTranscriptionRepository(session=session).save_transcription(record)
            except TranscriptionAlreadyStoredError:
                session.rollback()
                logger.info("Another run stored these marks first; they are kept")
                return
            session.commit()
