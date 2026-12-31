"""Job use cases of the API: create a job from an uploaded PDF, read jobs, delete a job."""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.ai_usage import ModelTokenUsage
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import Job, JobId, JobPage
from app.services.common.unused_files import UnusedFilesContext, remove_unused_files

# Re-exported: the fallback name is part of what this module promises about upload names.
from app.services.common.upload_checks import FALLBACK_UPLOAD_FILE_NAME as FALLBACK_UPLOAD_FILE_NAME
from app.services.common.upload_checks import check_uploaded_pdf, display_file_name
from app.storage.engine.file_store import FileStore
from app.storage.engine.job_deletion import JobDeletionRepository
from app.storage.repositories.ai_usage_repository import AiUsageRepository
from app.storage.repositories.job_repository import JobRepository, NewJob
from app.storage.repositories.page_repository import PageRepository
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from app.storage.repositories.reading_choice_repository import ReadingChoiceRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PdfUpload:
    """A file as the user uploaded it, before it is checked.

    Attributes:
        file_name: The name the browser sent, if any. Only shown in the job list.
        content: The file's bytes, at most one byte more than the upload limit.
        check_parts_first: Whether the user wants to confirm the parts before the reading.
        read_overnight: Whether the user wants the cheaper, delayed reading.
    """

    file_name: str | None
    content: bytes
    check_parts_first: bool = False
    read_overnight: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class JobWithPages:
    """A job together with its pages, in page order (empty until the pages are prepared).

    Attributes:
        job: The job.
        pages: Its pages, in page order.
        scan_count: The files uploaded for it: the PDF and its part sheets.
        score_saved_at: When the score last changed, None without a score.
    """

    job: Job
    pages: tuple[JobPage, ...]
    model_usages: tuple[ModelTokenUsage, ...]
    has_reading_choice: bool
    scan_count: int
    score_saved_at: datetime | None


class JobService:
    """Creates jobs from uploads, reads jobs with their pages and deletes jobs."""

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

    def create_job_from_upload(self, upload: PdfUpload) -> JobWithPages:
        """Check the upload, store the PDF and create a job in state `uploaded`.

        The worker picks the job up from the database. Uploading the same PDF again creates a
        new job; its pages then come from the stored AI results.

        Raises:
            InvalidUploadError: The file is too large, has too many pages or is not a PDF.
        """
        check_uploaded_pdf(content=upload.content, settings=self._settings)
        pdf_hash = content_hash_of_bytes(upload.content)
        is_read_overnight = upload.read_overnight and self._settings.overnight_reading_enabled
        new_job = NewJob(
            upload_file_name=display_file_name(upload.file_name),
            pdf_sha256=pdf_hash.sha256_hex,
            # The overnight lane only reads confirmed jobs, so the first look stays prompt.
            check_parts_first=upload.check_parts_first or is_read_overnight,
            read_overnight=is_read_overnight,
        )
        with self._session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            # Creating the job took the database write lock, so deleting another job with the
            # same PDF cannot remove the file between saving it and committing this job.
            self._file_store.save_pdf(pdf_bytes=upload.content)
            session.commit()
        return JobWithPages(
            job=job,
            pages=(),
            model_usages=(),
            has_reading_choice=False,
            scan_count=1,
            score_saved_at=None,
        )

    def delete_job(self, job_id: JobId) -> None:
        """Delete the job with its score, review, page images and PDF.

        Files another job also uses stay. So do the stored AI results, so uploading the same
        sheet again costs nothing.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the worker is busy with the job.
        """
        with self._session_factory() as session:
            job_files = JobDeletionRepository(session=session).delete_job(job_id)
            session.commit()
        logger.info("Job %s deleted", job_id)
        context = UnusedFilesContext(
            session_factory=self._session_factory, file_store=self._file_store, job_id=job_id
        )
        remove_unused_files(context=context, job_files=job_files)

    def get_job_with_pages(self, job_id: JobId) -> JobWithPages:
        """Return the job with its pages, or raise `JobNotFoundError`."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            return load_job_with_pages(session=session, job=job)

    def list_jobs_with_pages_newest_first(self) -> list[JobWithPages]:
        """Return every job with its pages, the most recently created job first."""
        with self._session_factory() as session:
            jobs = JobRepository(session=session).list_jobs_newest_first()
            return [load_job_with_pages(session=session, job=job) for job in jobs]


def load_job_with_pages(*, session: Session, job: Job) -> JobWithPages:
    """Read what the API tells about `job` through the caller's session."""
    part_sheets = PartSheetRepository(session=session).list_part_sheets(job.id)
    return JobWithPages(
        job=job,
        pages=tuple(PageRepository(session=session).list_pages(job.id)),
        model_usages=AiUsageRepository(session=session).list_usage(job.id),
        has_reading_choice=ReadingChoiceRepository(session=session).has_choice(job.id),
        scan_count=1 + len(part_sheets),
        score_saved_at=ScoreVersionRepository(session=session).get_last_saved_at(job.id),
    )
