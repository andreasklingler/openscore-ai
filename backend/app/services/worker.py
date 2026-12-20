"""The job worker: claims uploaded jobs from the database and runs the pipeline on them.

One worker process runs next to the API (docs/adr/0002-job-queue-in-the-database.md). It
polls the database, claims one job at a time and prepares its pages. Transcribing the pages
is added by a later work package; until then a prepared job waits in `transcribing`.
"""

import logging
import threading
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.content_hash import ContentHash
from app.domain.jobs import Job, JobFailureReason, JobId, JobState
from app.domain.uploads import PdfUnreadableError
from app.services.page_preparation import page_images_from_pdf
from app.storage.file_store import FileStore
from app.storage.job_repository import JobRepository
from app.storage.page_repository import PageKey, PageRepository, PreparedPage

logger = logging.getLogger(__name__)

# The running states whose jobs crash recovery restarts. `transcribing` joins once the worker
# reads pages; until then prepared jobs wait in `transcribing`, and restarting them on every
# worker start would fail them after two restarts.
RECOVERED_JOB_STATES = frozenset({JobState.PREPARING})


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerDependencies:
    """What the worker needs to reach the database and the files.

    Attributes:
        session_factory: Opens database sessions.
        file_store: Loads uploaded PDFs and stores page images.
        settings: Rendering resolution and poll interval.
    """

    session_factory: sessionmaker[Session]
    file_store: FileStore
    settings: AppSettings


class JobWorker:
    """Runs jobs one at a time until it is told to stop."""

    def __init__(self, *, dependencies: WorkerDependencies) -> None:
        """Use the given database, file store and settings."""
        self._session_factory = dependencies.session_factory
        self._file_store = dependencies.file_store
        self._settings = dependencies.settings

    def recover_interrupted_jobs(self) -> None:
        """Restart the jobs and page retries a crash interrupted, up to the recovery limits.

        Call once at start, before any job is claimed. Work that was recovered too often fails
        instead (docs/spec/modules/jobs-and-storage.md#worker): a job with `internal_error`, a
        page retry with `worker_crashed`. Logs carry ids, page numbers and counts only.
        """
        self._recover_interrupted_jobs()
        self._recover_interrupted_page_retries()

    def _recover_interrupted_jobs(self) -> None:
        """Return interrupted jobs to `uploaded`, or fail those at the recovery limit."""
        with self._session_factory() as session:
            job_recovery = JobRepository(session=session).recover_interrupted_jobs(
                interrupted_states=RECOVERED_JOB_STATES
            )
            session.commit()
        for restarted_job in job_recovery.restarted_jobs:
            logger.warning(
                "Job %s was interrupted; it runs again (recovery %d)",
                restarted_job.id,
                restarted_job.recovery_count,
            )
        for failed_job in job_recovery.failed_jobs:
            logger.error(
                "Job %s failed: interrupted again after %d recoveries",
                failed_job.id,
                failed_job.recovery_count,
            )

    def _recover_interrupted_page_retries(self) -> None:
        """Queue interrupted page retries again, or fail those at the recovery limit.

        A failed retry returns its job to `ready_for_review` in the same transaction, so the
        job keeps its score and decisions and the user sees the page as failed.
        """
        with self._session_factory() as session:
            page_recovery = PageRepository(session=session).recover_interrupted_page_retries()
            job_repository = JobRepository(session=session)
            for failed_page in page_recovery.failed_pages:
                job_repository.set_job_state(
                    job_id=failed_page.job_id, state=JobState.READY_FOR_REVIEW
                )
            session.commit()
        for requeued_page in page_recovery.requeued_pages:
            logger.warning(
                "Job %s page %d retry was interrupted; it is queued again (recovery %d)",
                requeued_page.job_id,
                requeued_page.page_number,
                requeued_page.retry_recovery_count,
            )
        for failed_page in page_recovery.failed_pages:
            logger.error(
                "Job %s page %d retry failed: interrupted again after %d recoveries",
                failed_page.job_id,
                failed_page.page_number,
                failed_page.retry_recovery_count,
            )

    def run_until_stopped(self, *, stop_event: threading.Event) -> None:
        """Run jobs until `stop_event` is set, waiting the poll interval whenever idle."""
        poll_interval_seconds = self._settings.worker_poll_interval_seconds
        while not stop_event.is_set():
            has_run_a_job = self.run_next_job()
            if not has_run_a_job:
                stop_event.wait(timeout=poll_interval_seconds)

    def run_next_job(self) -> bool:
        """Claim the oldest uploaded job and run it. Return whether there was a job to run.

        A job never stays half done: an unreadable PDF fails it with `pdf_unreadable`, and any
        other error fails it with `internal_error`, so a broken job does not run again on every
        restart.
        """
        job = self._claim_oldest_uploaded_job()
        if job is None:
            return False
        logger.info("Job %s claimed", job.id)
        try:
            self._prepare_pages(job)
        except PdfUnreadableError:
            logger.info("Job %s failed: the PDF cannot be read", job.id)
            self._mark_job_failed(job_id=job.id, failure_reason=JobFailureReason.PDF_UNREADABLE)
        # Any other error is a bug or a broken volume. Catching everything keeps the worker
        # alive for the next job, and the job records the failure instead of looping. Only the
        # error type is logged: messages and tracebacks may contain sheet contents.
        except Exception as error:  # noqa: BLE001 - see the comment above
            logger.error("Job %s failed with unexpected %s", job.id, type(error).__name__)
            self._mark_job_failed(job_id=job.id, failure_reason=JobFailureReason.INTERNAL_ERROR)
        return True

    def _claim_oldest_uploaded_job(self) -> Job | None:
        """Claim the oldest uploaded job in its own committed transaction."""
        with self._session_factory() as session:
            job = JobRepository(session=session).claim_oldest_uploaded_job()
            session.commit()
        return job

    def _prepare_pages(self, job: Job) -> None:
        """Render the job's pages, store their images and move the job to `transcribing`.

        Pages are upserted on (job, page number) in one transaction with the state change, so
        a re-run after a crash leaves exactly one row per page.
        """
        pdf_hash = ContentHash(sha256_hex=job.pdf_sha256)
        pdf_bytes = self._file_store.load_pdf(pdf_hash=pdf_hash)
        page_images = page_images_from_pdf(pdf_bytes=pdf_bytes, settings=self._settings)
        with self._session_factory() as session:
            page_repository = PageRepository(session=session)
            for page_image in page_images:
                image_hash = self._file_store.save_page_image(png_bytes=page_image.png_bytes)
                page_key = PageKey(job_id=job.id, page_number=page_image.page_number)
                prepared_page = PreparedPage(page=page_key, image_sha256=image_hash.sha256_hex)
                page_repository.save_prepared_page(prepared_page)
            job_repository = JobRepository(session=session)
            job_repository.set_page_count(job_id=job.id, page_count=len(page_images))
            job_repository.set_job_state(job_id=job.id, state=JobState.TRANSCRIBING)
            session.commit()
        logger.info("Job %s prepared %d pages", job.id, len(page_images))

    def _mark_job_failed(self, *, job_id: JobId, failure_reason: JobFailureReason) -> None:
        """Fail the job with `failure_reason` in a fresh transaction."""
        with self._session_factory() as session:
            JobRepository(session=session).mark_job_failed(
                job_id=job_id, failure_reason=failure_reason
            )
            session.commit()
