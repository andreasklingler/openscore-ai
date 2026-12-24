"""Read a part sheet in the worker: the same pipeline as for the score, into a score of its own.

Prepare the pages, read them with the AI (stored answers cost nothing), assemble them without
a survey or reading choice, and save the result on the part sheet with its source marked. A
part sheet never changes the job: whatever goes wrong fails only the sheet.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.job import (
    JobFailureReason,
)
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetKey,
)
from app.domain.jobs.uploads import (
    PdfUnreadableError,
)
from app.domain.score.model.source_scores import (
    score_as_source,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.llm.transcription.notes.settings import (
    transcription_settings_from_app_settings,
)
from app.services.common.page_preparation import (
    page_images_from_pdf,
)
from app.services.reading.job_transcription_progress import (
    ModelTokenLimit,
    OwnLimitTokenBudget,
)
from app.services.reading.page_layout_finding import (
    find_page_layout,
)
from app.services.reading.sheet_arrangement import (
    SheetKnowledge,
    converted_pages,
    part_assignment_for_pages,
    score_from_read_pages,
)
from app.services.reading.sheet_transcription import (
    SheetPage,
    SheetReadability,
    SheetTranscriptionRequest,
    SheetTranscriptionResult,
    SheetTranscriptionService,
    sheet_readability_of_pages,
)
from app.services.survey.job_survey import (
    load_sheet_knowledge,
)
from app.storage.engine.file_store import (
    FileStore,
)
from app.storage.repositories.part_sheet_repository import (
    PartSheetRepository,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetReaderDependencies:
    """What reading a part sheet needs to reach the database, the files and the AI.

    Attributes:
        session_factory: Opens database sessions.
        file_store: Loads the PDF and stores the page images.
        settings: Rendering, transcription settings and the token limit of one sheet.
        sheet_transcription: Reads pages and their stored AI results.
        event_loop_runner: Runs the async page reading on the worker's one event loop.
    """

    session_factory: sessionmaker[Session]
    file_store: FileStore
    settings: AppSettings
    sheet_transcription: SheetTranscriptionService
    event_loop_runner: asyncio.Runner


class PartSheetReader:
    """Reads claimed part sheets, one at a time, for the worker."""

    def __init__(self, *, dependencies: PartSheetReaderDependencies) -> None:
        """Use the given database, file store, settings and transcription service."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._settings = dependencies.settings
        self._sheet_transcription = dependencies.sheet_transcription
        self._event_loop_runner = dependencies.event_loop_runner

    def read_claimed_part_sheet(self, part_sheet: PartSheet) -> None:
        """Read a sheet the worker moved to `reading` and store the outcome.

        Args:
            part_sheet: The claimed part sheet.
        """
        key = PartSheetKey(job_id=part_sheet.job_id, source_number=part_sheet.source_number)
        logger.info("Job %s part sheet %d is read", key.job_id, key.source_number)
        try:
            self._read(part_sheet=part_sheet, key=key)
        except PdfUnreadableError:
            self._fail(key=key, failure_reason=JobFailureReason.PDF_UNREADABLE)
        # Any other error is a bug or a broken volume. Catching everything keeps the worker
        # alive. Only the error type is logged: messages may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error(
                "Job %s part sheet %d failed with unexpected %s",
                key.job_id,
                key.source_number,
                type(error).__name__,
            )
            self._fail(key=key, failure_reason=JobFailureReason.INTERNAL_ERROR)

    def _lyrics_language(self, key: PartSheetKey) -> LyricsLanguage | None:
        """A part sheet is sung in the language of the job's score."""
        with self._session_factory() as session:
            return load_sheet_knowledge(session=session, job_id=key.job_id).lyrics_language()

    def _read(self, *, part_sheet: PartSheet, key: PartSheetKey) -> None:
        pages = self._prepare_pages(part_sheet=part_sheet, key=key)
        request = SheetTranscriptionRequest(
            job_id=key.job_id,
            pages=pages,
            settings=transcription_settings_from_app_settings(settings=self._settings),
            # Each sheet gets the limit of a whole sheet of its own and counts on the job.
            budget=OwnLimitTokenBudget(
                job_id=key.job_id,
                session_factory=self._session_factory,
                model_limit=ModelTokenLimit(
                    model=self._settings.transcription_model,
                    token_limit=self._settings.sheet_token_limit,
                ),
            ),
            parallel_pages=self._settings.transcription_parallel_pages,
            lyrics_language=self._lyrics_language(key),
        )
        reading = self._sheet_transcription.transcribe_whole_sheet(request=request)
        result = self._event_loop_runner.run(reading)
        readability = sheet_readability_of_pages(converted_pages(result.pages))
        match readability:
            case SheetReadability.READABLE:
                self._save_read_score(key=key, result=result)
            case SheetReadability.ALL_PAGES_FAILED:
                self._fail(key=key, failure_reason=JobFailureReason.ALL_PAGES_FAILED)
            case SheetReadability.NO_MUSIC_FOUND:
                self._fail(key=key, failure_reason=JobFailureReason.NO_MUSIC_FOUND)
            case _:
                assert_never(readability)

    def _save_read_score(self, *, key: PartSheetKey, result: SheetTranscriptionResult) -> None:
        knowledge = SheetKnowledge()
        part_assignment = part_assignment_for_pages(result.pages, knowledge=knowledge)
        score = score_from_read_pages(
            result.pages, part_assignment=part_assignment, knowledge=knowledge
        ).score
        marked_score = score_as_source(score=score, source_number=key.source_number)
        with self._session_factory() as session:
            PartSheetRepository(session=session).save_read_score(key=key, score=marked_score)
            session.commit()
        logger.info("Job %s part sheet %d was read", key.job_id, key.source_number)

    def _prepare_pages(self, *, part_sheet: PartSheet, key: PartSheetKey) -> tuple[SheetPage, ...]:
        """Render the sheet's pages, store their images and find their layouts."""
        pdf_hash = ContentHash(sha256_hex=part_sheet.pdf_sha256)
        pdf_bytes = self._file_store.load_pdf(pdf_hash=pdf_hash)
        page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=self._settings)
        # Found before the transaction starts: the analysis takes a while.
        page_layouts = [find_page_layout(page_image) for page_image in page_images]
        with self._session_factory() as session:
            repository = PartSheetRepository(session=session)
            repository.lock(key)
            image_hashes = [
                self._file_store.save_page_image(png_bytes=page_image.png_bytes).sha256_hex
                for page_image in page_images
            ]
            repository.save_page_images(key=key, image_hashes=image_hashes)
            session.commit()
        return tuple(
            SheetPage(
                page_number=page_image.page_number,
                png_bytes=page_image.png_bytes,
                page_layout=page_layout,
            )
            for page_image, page_layout in zip(page_images, page_layouts, strict=True)
        )

    def _fail(self, *, key: PartSheetKey, failure_reason: JobFailureReason) -> None:
        logger.info(
            "Job %s part sheet %d failed: %s", key.job_id, key.source_number, failure_reason
        )
        with self._session_factory() as session:
            PartSheetRepository(session=session).mark_failed(key=key, failure_reason=failure_reason)
            session.commit()
