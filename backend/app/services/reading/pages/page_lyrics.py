"""Read and keep the sung words of pages whose notes were already read.

A further AI call of a reading with lyrics. A page whose lyrics call fails keeps its notes and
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
from app.llm.transcription.lyrics.lyrics_request import SungPage
from app.llm.transcription.lyrics.lyrics_stage import PageLyrics, run_lyrics_stage
from app.llm.transcription.lyrics.lyrics_stored_results import (
    lyrics_cache_key,
    lyrics_from_record,
    record_from_lyrics,
)
from app.llm.transcription.notes.page_request import PageTranscriptionRequest
from app.llm.transcription.notes.settings import TranscriptionSettings
from app.storage.repositories.stored_transcription_repository import StoredTranscriptionRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadLyrics:
    """The words of a page, and whether they came from the store instead of a new call."""

    lyrics: PageLyrics
    from_stored_result: bool


class PageLyricsReader:
    """Finds the stored words of a page, or reads them with the AI and stores them."""

    def __init__(self, *, client: LlmClient, session_factory: sessionmaker[Session]) -> None:
        """Read with `client`; find and store answers through `session_factory`."""
        self._client = client
        self._session_factory = session_factory

    def stored_lyrics(
        self, *, page: SungPage, settings: TranscriptionSettings
    ) -> PageLyrics | None:
        """Return the usable words stored for exactly these notes, or None. Never calls the AI.

        A page may have been read in the other answer format, so that one is looked up too.
        """
        for short_format in (settings.short_marks_and_lyrics, not settings.short_marks_and_lyrics):
            tried_settings = replace(settings, short_marks_and_lyrics=short_format)
            stored = self._usable_lyrics(self._cache_key(page=page, settings=tried_settings))
            if stored is not None:
                return stored
        return None

    def _usable_lyrics(self, cache_key: TranscriptionCacheKey) -> PageLyrics | None:
        try:
            return self._find(cache_key)
        except InvalidLlmOutputError:
            logger.warning("Stored lyrics no longer match the schema and are not used")
            return None

    async def read_lyrics(
        self, *, page: SungPage, request: PageTranscriptionRequest
    ) -> ReadLyrics | None:
        """Return the words of the page, or None if they could not be read."""
        cache_key = self._cache_key(page=page, settings=request.settings)
        stored = self._usable_lyrics(cache_key)
        if stored is not None:
            return ReadLyrics(lyrics=stored, from_stored_result=True)
        try:
            lyrics = await run_lyrics_stage(request=request, page=page, client=self._client)
        except (LlmCallError, InvalidLlmOutputError, SheetBudgetExceededError) as error:
            logger.warning(
                "Lyrics not read job_id=%s page_number=%d error=%s",
                request.job_id,
                request.page_number,
                type(error).__name__,
            )
            return None
        self._store(cache_key=cache_key, lyrics=lyrics)
        return ReadLyrics(lyrics=lyrics, from_stored_result=False)

    def _cache_key(
        self, *, page: SungPage, settings: TranscriptionSettings
    ) -> TranscriptionCacheKey:
        return lyrics_cache_key(page=page, settings=settings, provider=self._client.provider)

    def _find(self, cache_key: TranscriptionCacheKey) -> PageLyrics | None:
        with self._session_factory() as session:
            record = StoredTranscriptionRepository(session=session).find_transcription(cache_key)
        if record is None:
            return None
        return lyrics_from_record(record=record)

    def _store(self, *, cache_key: TranscriptionCacheKey, lyrics: PageLyrics) -> None:
        record = record_from_lyrics(cache_key=cache_key, lyrics=lyrics)
        with self._session_factory() as session:
            try:
                StoredTranscriptionRepository(session=session).save_transcription(record)
            except TranscriptionAlreadyStoredError:
                session.rollback()
                logger.info("Another run stored these lyrics first; they are kept")
                return
            session.commit()
