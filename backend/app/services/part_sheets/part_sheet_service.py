"""Part sheet use cases of the API: upload further PDFs for a job, list, match and remove them."""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import ContentHash, content_hash_of_bytes
from app.domain.jobs.job import JobId, JobPageNotFoundError, JobState, require_job_state_in
from app.domain.jobs.part_sheet import (
    PartSheet,
    PartSheetCheckState,
    PartSheetKey,
    PartSheetNotReadError,
    PartSheetState,
    ScanPlacementConflictError,
    TooManyPartSheetsError,
    UnknownScorePartError,
)
from app.domain.part_sheets.comparing.matching import suggested_part_of_sheet
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score
from app.services.common.image_uploads import pdf_of_upload
from app.services.common.unused_files import UnusedFilesContext, remove_unused_files
from app.services.common.upload_checks import check_uploaded_pdf, display_file_name
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.part_sheet_repository import NewPartSheet, PartSheetRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

# A choir and a small orchestra fit; it only stops runaway uploads, each of which costs money.
MAXIMUM_PART_SHEETS_PER_JOB = 30
# A failed job has no score that a part sheet could help with.
JOB_STATES_TAKING_PART_SHEETS = frozenset(JobState) - {JobState.FAILED}

JOB_STATES_TAKING_PART_CHOICES = frozenset({JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE})

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetUpload:
    """A part sheet as the user uploaded it, before it is checked.

    Attributes:
        file_name: The name the browser sent, if any.
        content: The file's bytes, at most one byte more than the upload limit.
    """

    file_name: str | None
    content: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class ScorePartName:
    """A part of the score a sheet can be matched to."""

    part_id: ElementId
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestedPartSheet:
    """A part sheet with the part it most likely is, None before it is read or when unclear."""

    part_sheet: PartSheet
    suggested_part_id: ElementId | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetOverview:
    """A job's part sheets and the parts of its score, empty while the job has no score."""

    sheets: tuple[SuggestedPartSheet, ...]
    score_parts: tuple[ScorePartName, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PartChoice:
    """Which part of the score the user says a sheet is; None takes the answer back."""

    key: PartSheetKey
    part_id: ElementId | None


class PartSheetService:
    """Adds part sheets to jobs, lists them, matches them to parts and removes them."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        file_store: FileStore,
        settings: AppSettings,
    ) -> None:
        """Use `session_factory` for the database, `file_store` for the PDFs, and the limits."""
        self._session_factory = session_factory
        self._file_store = file_store
        self._settings = settings

    def add_part_sheet(self, *, job_id: JobId, upload: PartSheetUpload) -> PartSheet:
        """Check the upload, store it as a PDF and add it to the job; the worker reads it.

        Raises:
            InvalidUploadError: The file is too large, has too many pages or is no PDF, JPG or PNG.
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is failed.
            TooManyPartSheetsError: If the job has the most part sheets it can have.
        """
        pdf_bytes = pdf_of_upload(content=upload.content, settings=self._settings)
        check_uploaded_pdf(content=pdf_bytes, settings=self._settings)
        new_part_sheet = NewPartSheet(
            job_id=job_id,
            upload_file_name=display_file_name(upload.file_name),
            pdf_sha256=content_hash_of_bytes(pdf_bytes).sha256_hex,
        )
        with self._session_factory() as session:
            repository = PartSheetRepository(session=session)
            # Adding counts the source number up, which takes the database write lock, so the
            # checks below and the saved file stay true until the commit.
            part_sheet = repository.add_part_sheet(new_part_sheet)
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=JOB_STATES_TAKING_PART_SHEETS)
            if len(repository.list_part_sheets(job_id)) > MAXIMUM_PART_SHEETS_PER_JOB:
                message = f"A job can have at most {MAXIMUM_PART_SHEETS_PER_JOB} part sheets."
                raise TooManyPartSheetsError(message=message)
            self._file_store.save_pdf(pdf_bytes=pdf_bytes)
            JobRepository(session=session).mark_changed(job_id)
            session.commit()
        logger.info("Job %s got part sheet %d", job_id, part_sheet.source_number)
        return part_sheet

    def overview(self, job_id: JobId) -> PartSheetOverview:
        """The job's part sheets in upload order; unconfirmed ones with their suggested part.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            score = _current_score(session=session, job_id=job_id)
            repository = PartSheetRepository(session=session)
            sheets = tuple(
                _with_suggestion(repository=repository, part_sheet=part_sheet, score=score)
                for part_sheet in repository.list_part_sheets(job_id)
            )
        score_parts = () if score is None else score.parts
        return PartSheetOverview(
            sheets=sheets,
            score_parts=tuple(
                ScorePartName(part_id=part.element_id, name=part.name) for part in score_parts
            ),
        )

    def load_page_image(self, *, key: PartSheetKey, page_number: int) -> bytes:
        """Return the PNG of one page of a part sheet.

        Raises:
            PartSheetNotFoundError: If the job has no such part sheet.
            JobPageNotFoundError: If the sheet has no page with that number.
        """
        with self._session_factory() as session:
            repository = PartSheetRepository(session=session)
            repository.get_part_sheet(key)
            image_hashes = repository.list_page_image_hashes(key)
        if not 1 <= page_number <= len(image_hashes):
            message = f"The part sheet has no page {page_number}."
            raise JobPageNotFoundError(message=message)
        image_hash = ContentHash(sha256_hex=image_hashes[page_number - 1])
        return self._file_store.load_page_image(image_hash=image_hash)

    def choose_part(self, choice: PartChoice) -> PartSheet:
        """Store which part of the score a sheet is, as the user confirmed it.

        Raises:
            JobNotFoundError: If there is no job with the choice's job id.
            JobStateConflictError: If the job is not under review.
            PartSheetNotFoundError: If the job has no such part sheet.
            PartSheetNotReadError: If the sheet was not read.
            UnknownScorePartError: If the score has no such part.
        """
        job_id = choice.key.job_id
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=JOB_STATES_TAKING_PART_CHOICES)
            score = _current_score(session=session, job_id=job_id)
            repository = PartSheetRepository(session=session)
            # Locked before the sheet is read, so it cannot be added to the score meanwhile.
            repository.lock(choice.key)
            part_sheet = repository.get_part_sheet(choice.key)
            if part_sheet.state is not PartSheetState.READ:
                message = "The part sheet was not read yet."
                raise PartSheetNotReadError(message=message)
            if part_sheet.merged_version is not None:
                message = "The scan is part of the score, so it cannot check the score."
                raise ScanPlacementConflictError(message=message)
            part_ids = () if score is None else tuple(part.element_id for part in score.parts)
            if choice.part_id is not None and choice.part_id not in part_ids:
                raise UnknownScorePartError(message="The score has no such part.")
            if part_sheet.matched_part_id != choice.part_id:
                self._match_anew(session=session, choice=choice)
            part_sheet = repository.get_part_sheet(choice.key)
            session.commit()
        return part_sheet

    def _match_anew(self, *, session: Session, choice: PartChoice) -> None:
        """Store the new part, drop what the AI settled for the old one and ask for a check."""
        repository = PartSheetRepository(session=session)
        repository.set_matched_part(key=choice.key, part_id=choice.part_id)
        AiResolutionRepository(session=session).remove_sheet_resolutions(
            job_id=choice.key.job_id, sheet_source_number=choice.key.source_number
        )
        is_to_check = choice.part_id is not None and self._settings.review_ai_solving_enabled
        check_state = PartSheetCheckState.WAITING if is_to_check else None
        repository.set_check_state(key=choice.key, check_state=check_state)

    def delete_part_sheet(self, key: PartSheetKey) -> None:
        """Remove a part sheet with its files, unless another upload uses them.

        Raises:
            PartSheetNotFoundError: If the job has no such part sheet.
            JobStateConflictError: If the worker is reading it.
        """
        with self._session_factory() as session:
            job_files = PartSheetRepository(session=session).delete_part_sheet(key)
            AiResolutionRepository(session=session).remove_sheet_resolutions(
                job_id=key.job_id, sheet_source_number=key.source_number
            )
            JobRepository(session=session).mark_changed(key.job_id)
            session.commit()
        logger.info("Job %s part sheet %d deleted", key.job_id, key.source_number)
        context = UnusedFilesContext(
            session_factory=self._session_factory,
            file_store=self._file_store,
            job_id=key.job_id,
        )
        remove_unused_files(context=context, job_files=job_files)


def _current_score(*, session: Session, job_id: JobId) -> Score | None:
    """The job's current score, or None while it has none."""
    repository = ScoreVersionRepository(session=session)
    if repository.get_current_version_number(job_id) is None:
        return None
    return repository.get_current_version(job_id).score


def _with_suggestion(
    *, repository: PartSheetRepository, part_sheet: PartSheet, score: Score | None
) -> SuggestedPartSheet:
    key = PartSheetKey(job_id=part_sheet.job_id, source_number=part_sheet.source_number)
    sheet_score = repository.get_read_score(key)
    suggested_part_id = _suggested_part(part_sheet=part_sheet, sheet_score=sheet_score, score=score)
    return SuggestedPartSheet(part_sheet=part_sheet, suggested_part_id=suggested_part_id)


def _suggested_part(
    *, part_sheet: PartSheet, sheet_score: Score | None, score: Score | None
) -> ElementId | None:
    """A part is suggested for an unmatched sheet, once it and the score have been read."""
    is_matched = part_sheet.matched_part_id is not None
    if is_matched or score is None or sheet_score is None:
        return None
    return suggested_part_of_sheet(
        score=score, sheet_score=sheet_score, upload_file_name=part_sheet.upload_file_name
    )
