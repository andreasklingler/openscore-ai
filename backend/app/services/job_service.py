"""Job use cases of the API: create a job from an uploaded PDF, read jobs, delete a job."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BYTES_PER_MEGABYTE, AppSettings
from app.domain.jobs.ai_usage import ModelTokenUsage
from app.domain.jobs.content_hash import ContentHash, content_hash_of_bytes
from app.domain.jobs.job import UPLOAD_FILE_NAME_MAX_LENGTH, Job, JobId, JobPage
from app.domain.jobs.uploads import InvalidUploadError
from app.services.page_preparation import count_pdf_pages
from app.storage.ai_usage_repository import AiUsageRepository
from app.storage.file_store import FileStore
from app.storage.job_deletion import JobDeletionRepository, JobFiles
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
        self._check_upload_size(upload)
        self._check_upload_page_count(upload)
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
        self._remove_unused_files(job_id=job_id, job_files=job_files)

    def _remove_unused_files(self, *, job_id: JobId, job_files: JobFiles) -> None:
        """Remove the files of a deleted job that no other job uses.

        The job is already gone, so whatever goes wrong here is only logged.
        """
        try:
            with self._session_factory() as session:
                repository = JobDeletionRepository(session=session)
                unused_files = repository.lock_and_find_unused_files(job_files)
                self._remove_files(job_id=job_id, unused_files=unused_files)
        except OperationalError:
            logger.warning("Job %s: the database was busy, its files stay", job_id)

    def _remove_files(self, *, job_id: JobId, unused_files: JobFiles) -> None:
        """Remove each file on its own, so one that cannot be removed does not keep the rest."""
        for pdf_hash in unused_files.pdf_hashes:
            content_hash = ContentHash(sha256_hex=pdf_hash)
            _remove_or_log(
                job_id=job_id,
                remove=partial(self._file_store.delete_pdf, pdf_hash=content_hash),
            )
        for image_hash in unused_files.page_image_hashes:
            content_hash = ContentHash(sha256_hex=image_hash)
            _remove_or_log(
                job_id=job_id,
                remove=partial(self._file_store.delete_page_image, image_hash=content_hash),
            )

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

    def _check_upload_size(self, upload: PdfUpload) -> None:
        """Raise `InvalidUploadError` if the upload is larger than the configured limit."""
        max_upload_bytes = self._settings.max_upload_bytes
        if len(upload.content) > max_upload_bytes:
            max_megabytes = max_upload_bytes // BYTES_PER_MEGABYTE
            message = f"The file is larger than {max_megabytes} MB."
            raise InvalidUploadError(message=message)

    def _check_upload_page_count(self, upload: PdfUpload) -> None:
        """Raise `InvalidUploadError` for a non-PDF, too many pages or a page too large."""
        page_count = count_pdf_pages(pdf_bytes=upload.content, settings=self._settings)
        max_upload_pages = self._settings.max_upload_pages
        if page_count > max_upload_pages:
            message = f"The PDF has {page_count} pages; at most {max_upload_pages} are allowed."
            raise InvalidUploadError(message=message)


def _remove_or_log(*, job_id: JobId, remove: Callable[[], None]) -> None:
    """Run `remove`; a file the system refuses to delete (e.g. still open) is only logged."""
    try:
        remove()
    except OSError as error:
        logger.warning("Job %s: a file stays after %s", job_id, type(error).__name__)


def display_file_name(raw_file_name: str | None) -> str:
    """The upload's file name as shown in the job list: without folders, and not too long.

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
