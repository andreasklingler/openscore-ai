"""Jobs put straight into the database and file store, in the state an API test needs."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.api.shared.error_responses import ErrorResponse
from app.domain.jobs.job import Job, JobFailureReason, JobState, PageFailureReason, PageStatus
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode
from app.storage.engine.file_store import FileStore
from app.storage.repositories.job_repository import JobRepository, NewJob
from app.storage.repositories.page_repository import PageKey, PageRepository, PreparedPage
from app.storage.repositories.score_version_repository import ScoreVersionRepository

# Stand-ins for rendered pages: the route returns the stored bytes unchanged.
FIRST_PAGE_PNG = b"\x89PNG first page"
SECOND_PAGE_PNG = b"\x89PNG second page"


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredJobs:
    """Puts jobs straight into the database and file store, in the state a test needs."""

    session_factory: sessionmaker[Session]
    file_store: FileStore

    def create_job(self) -> Job:
        new_job = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
        with self.session_factory() as session:
            job = JobRepository(session=session).create_job(new_job)
            session.commit()
        return job

    def create_job_with_pages(self, *, state: JobState) -> Job:
        """A two-page job in `state`; both pages are `pending` until a test changes them."""
        job = self.create_job()
        with self.session_factory() as session:
            for page_number, png_bytes in ((1, FIRST_PAGE_PNG), (2, SECOND_PAGE_PNG)):
                image_hash = self.file_store.save_page_image(png_bytes=png_bytes)
                page = PageKey(job_id=job.id, page_number=page_number)
                prepared_page = PreparedPage(page=page, image_sha256=image_hash.sha256_hex)
                PageRepository(session=session).save_prepared_page(prepared_page)
            JobRepository(session=session).set_job_state(job_id=job.id, state=state)
            session.commit()
        return job

    def create_job_ready_for_review(self, *, score: Score) -> Job:
        """A two-page job in review: page 1 read into `score`, page 2 failed."""
        job = self.create_job_with_pages(state=JobState.READY_FOR_REVIEW)
        with self.session_factory() as session:
            page_repository = PageRepository(session=session)
            page_repository.set_page_status(
                page=PageKey(job_id=job.id, page_number=1), status=PageStatus.OK
            )
            page_repository.mark_page_failed(
                page=PageKey(job_id=job.id, page_number=2),
                failure_reason=PageFailureReason.REFUSED,
            )
            ScoreVersionRepository(session=session).save_first_version(job_id=job.id, score=score)
            session.commit()
        return job

    def replace_page_image(self, *, page: PageKey, png_bytes: bytes) -> None:
        """Give a read page a picture, for what cuts bars out of it."""
        image_hash = self.file_store.save_page_image(png_bytes=png_bytes)
        with self.session_factory() as session:
            repository = PageRepository(session=session)
            prepared_page = PreparedPage(page=page, image_sha256=image_hash.sha256_hex)
            repository.save_prepared_page(prepared_page)
            repository.set_page_status(page=page, status=PageStatus.OK)
            session.commit()

    def set_job_state(self, *, job: Job, state: JobState) -> None:
        with self.session_factory() as session:
            JobRepository(session=session).set_job_state(job_id=job.id, state=state)
            session.commit()

    def save_next_version(self, *, job: Job, score: Score) -> None:
        with self.session_factory() as session:
            repository = ScoreVersionRepository(session=session)
            current_version = repository.get_current_version(job.id)
            repository.save_next_version(
                job_id=job.id, score=score, based_on_version=current_version.version
            )
            session.commit()

    def fail_job(self, job: Job) -> None:
        with self.session_factory() as session:
            JobRepository(session=session).mark_job_failed(
                job_id=job.id, failure_reason=JobFailureReason.ALL_PAGES_FAILED
            )
            session.commit()


def read_error_code(response_content: bytes) -> ErrorCode:
    return ErrorResponse.model_validate_json(response_content).error.code
