"""Job use cases of the API: create a job from an uploaded PDF, read jobs, delete a job."""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.jobs.ai_usage import ModelTokenUsage
from app.domain.jobs.content_hash import content_hash_of_bytes
from app.domain.jobs.job import UPLOAD_FILE_NAME_MAX_LENGTH, Job, JobId, JobPage
from app.services.unused_files import UnusedFilesContext, remove_unused_files
from app.services.upload_checks import check_uploaded_pdf
from app.storage.ai_usage_repository import AiUsageRepository
from app.storage.file_store import FileStore
from app.storage.job_deletion import JobDeletionRepository
from app.storage.job_repository import JobRepository, NewJob
from app.storage.page_repository import PageRepository
from app.storage.reading_choice_repository import ReadingChoiceRepository

FALLBACK_UPLOAD_FILE_NAME = "upload.pdf"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PdfUpload:
    """A file as the user uploaded it, before it is checked.

    Attributes:
        file_name: The name the browser sent, if any. Only shown in the job list.
        content: The file's bytes, at most one byte more than the upload limit.
        check_parts_first: Whether the user wants to confirm the parts before the reading.
    """

    file_name: str | None
    content: bytes
    check_parts_first: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class JobWithPages:
    """A job together with its pages, in page order (empty until the pages are prepared).

    Attributes:
        job: The job.
        pages: Its pages, in page order.
    """

    job: Job
    pages: tuple[JobPage, ...]
    model_usages: tuple[ModelTokenUsage, ...]
    has_reading_choice: bool = False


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
        new_job = NewJob(
            upload_file_name=display_file_name(upload.file_name),
            pdf_sha256=pdf_hash.sha256_hex,
            check_parts_first=upload.check_parts_first,
        )
        with self._session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            # Creating the job took the database write lock, so deleting another job with the
            # same PDF cannot remove the file between saving it and committing this job.
            self._file_store.save_pdf(pdf_bytes=upload.content)
            session.commit()
        return JobWithPages(job=job, pages=(), model_usages=())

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
        unused = UnusedFilesContext(
            session_factory=self._session_factory, file_store=self._file_store, job_id=job_id
        )
        remove_unused_files(context=unused, job_files=job_files)

    def get_job_with_pages(self, job_id: JobId) -> JobWithPages:
        """Return the job with its pages, or raise `JobNotFoundError`."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            pages = PageRepository(session=session).list_pages(job_id)
            model_usages = AiUsageRepository(session=session).list_usage(job_id)
            has_reading_choice = ReadingChoiceRepository(session=session).has_choice(job_id)
        return JobWithPages(
            job=job,
            pages=tuple(pages),
            model_usages=model_usages,
            has_reading_choice=has_reading_choice,
        )

    def list_jobs_with_pages_newest_first(self) -> list[JobWithPages]:
        """Return every job with its pages, the most recently created job first."""
        jobs_with_pages: list[JobWithPages] = []
        with self._session_factory() as session:
            page_repository = PageRepository(session=session)
            choice_repository = ReadingChoiceRepository(session=session)
            for job in JobRepository(session=session).list_jobs_newest_first():
                pages = page_repository.list_pages(job.id)
                job_with_pages = JobWithPages(
                    job=job,
                    pages=tuple(pages),
                    model_usages=AiUsageRepository(session=session).list_usage(job.id),
                    has_reading_choice=choice_repository.has_choice(job.id),
                )
                jobs_with_pages.append(job_with_pages)
        return jobs_with_pages


def display_file_name(raw_file_name: str | None) -> str:
    """The upload's file name as shown to the user: without folders, and not too long.

    Some browsers send a full Windows path (`C:` and folders); only the last part is kept. A
    missing or empty name becomes `upload.pdf`.
    """
    if raw_file_name is None:
        return FALLBACK_UPLOAD_FILE_NAME
    name_without_folders = raw_file_name.replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    trimmed_name = name_without_folders.strip()
    if trimmed_name == "":
        return FALLBACK_UPLOAD_FILE_NAME
    return trimmed_name[:UPLOAD_FILE_NAME_MAX_LENGTH]
