"""Part sheet use cases of the API: upload a further PDF for a job, list and remove them."""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import JobId, JobState, require_job_state_in
from app.domain.jobs.part_sheet import PartSheet, PartSheetKey, TooManyPartSheetsError
from app.services.job_service import display_file_name
from app.services.unused_files import UnusedFilesContext, remove_unused_files
from app.services.upload_checks import check_uploaded_pdf
from app.storage.file_store import FileStore
from app.storage.job_deletion import JobFiles
from app.storage.job_repository import JobRepository
from app.storage.part_sheet_repository import NewPartSheet, PartSheetRepository

# A choir and a small orchestra fit; it only stops runaway uploads, each of which costs money.
MAXIMUM_PART_SHEETS_PER_JOB = 30
# A finished or failed job has no review left that a part sheet could help with.
JOB_STATES_TAKING_PART_SHEETS = frozenset(JobState) - {JobState.REVIEWED, JobState.FAILED}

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


class PartSheetService:
    """Adds part sheets to jobs, lists and removes them."""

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
        """Check the upload, store the PDF and add it to the job; the worker reads it.

        Raises:
            InvalidUploadError: The file is too large, has too many pages or is not a PDF.
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is finished or failed.
            TooManyPartSheetsError: If the job has the most part sheets it can have.
        """
        check_uploaded_pdf(content=upload.content, settings=self._settings)
        new_part_sheet = NewPartSheet(
            job_id=job_id,
            upload_file_name=display_file_name(upload.file_name),
            pdf_sha256=content_hash_of_bytes(upload.content).sha256_hex,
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
            self._file_store.save_pdf(pdf_bytes=upload.content)
            session.commit()
        logger.info("Job %s got part sheet %d", job_id, part_sheet.source_number)
        return part_sheet

    def list_part_sheets(self, job_id: JobId) -> tuple[PartSheet, ...]:
        """The job's part sheets in upload order.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
        """
        with self._session_factory() as session:
            JobRepository(session=session).get_job(job_id)
            return PartSheetRepository(session=session).list_part_sheets(job_id)

    def delete_part_sheet(self, key: PartSheetKey) -> None:
        """Remove a part sheet with its files, unless another upload uses them.

        Raises:
            PartSheetNotFoundError: If the job has no such part sheet.
            JobStateConflictError: If the worker is reading it.
        """
        with self._session_factory() as session:
            repository = PartSheetRepository(session=session)
            job_files = JobFiles(
                pdf_hashes=frozenset({repository.get_part_sheet(key).pdf_sha256}),
                page_image_hashes=frozenset(repository.list_page_image_hashes(key)),
            )
            repository.delete_part_sheet(key)
            session.commit()
        logger.info("Job %s part sheet %d deleted", key.job_id, key.source_number)
        unused = UnusedFilesContext(
            session_factory=self._session_factory,
            file_store=self._file_store,
            job_id=key.job_id,
        )
        remove_unused_files(context=unused, job_files=job_files)
