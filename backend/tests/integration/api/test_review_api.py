"""The review routes: review state, page images and the score as MusicXML."""

from collections.abc import Iterator
from dataclasses import dataclass
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.error_responses import ErrorResponse
from app.api.review import ReviewStateResponse, SuggestedActionKind
from app.core.config import AppSettings
from app.domain.errors import ErrorCode
from app.domain.jobs import Job, JobFailureReason, JobState, PageFailureReason, PageStatus
from app.domain.score.score import Score
from app.main import create_app
from app.storage.database import create_database_engine, create_session_factory
from app.storage.file_store import FileStore
from app.storage.job_repository import JobRepository, NewJob
from app.storage.page_repository import PageKey, PageRepository, PreparedPage
from app.storage.score_version_repository import ScoreVersionRepository
from tests.sample_scores import smallest_score

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"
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


@pytest.fixture
def stored_jobs(app_settings: AppSettings) -> Iterator[StoredJobs]:
    engine = create_database_engine(app_settings.database_url)
    yield StoredJobs(
        session_factory=create_session_factory(engine),
        file_store=FileStore(data_directory=app_settings.data_directory),
    )
    engine.dispose()


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def read_error_code(response_content: bytes) -> ErrorCode:
    return ErrorResponse.model_validate_json(response_content).error.code


def test_review_state_lists_the_failed_page_first_then_the_score_issues(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    assert response.status_code == HTTPStatus.OK
    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 1
    assert review_state.job_state is JobState.READY_FOR_REVIEW
    assert review_state.failed_page_numbers == [2]
    assert review_state.decided_count == 0
    first_issue = review_state.open_issues[0]
    assert first_issue.issue_id == "transcription_failed:page 2:2"
    assert first_issue.suggested_action is SuggestedActionKind.RETRY_PAGE


def test_review_state_describes_a_low_confidence_rest_with_its_box(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    review_state = ReviewStateResponse.model_validate_json(response.content)
    issues_by_id = {issue.issue_id: issue for issue in review_state.open_issues}
    rest_issue = issues_by_id["low_confidence:P1-pg1-m1-v1-e1:confidence"]
    assert rest_issue.box is not None
    assert (rest_issue.box.x0, rest_issue.box.y1) == (0.125, 0.5)
    assert rest_issue.measure_index == 0


def test_review_state_uses_the_latest_score_version(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.save_next_version(job=job, score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    assert ReviewStateResponse.model_validate_json(response.content).score_version == 2


def test_review_state_is_available_while_a_page_is_retried(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=JobState.RETRYING_PAGE)

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.job_state is JobState.RETRYING_PAGE


def test_review_state_of_a_job_still_being_read_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_review_state_of_an_unknown_job_answers_not_found(client: TestClient) -> None:
    response = client.get(f"{JOBS_URL}/{UNKNOWN_JOB_ID}/review")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_page_image_returns_the_stored_png(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/pages/2/image")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "image/png"
    assert response.content == SECOND_PAGE_PNG


def test_page_image_of_a_failed_job_is_still_available(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)
    stored_jobs.fail_job(job)

    response = client.get(f"{JOBS_URL}/{job.id}/pages/1/image")

    assert response.content == FIRST_PAGE_PNG


def test_page_image_before_the_pages_are_prepared_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job()

    response = client.get(f"{JOBS_URL}/{job.id}/pages/1/image")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_page_image_of_a_page_the_job_does_not_have_answers_not_found(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/pages/3/image")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND


def test_page_image_of_page_zero_is_an_invalid_request(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/pages/0/image")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST


def test_score_musicxml_returns_the_requested_version_with_element_ids(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 1})

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/vnd.recordare.musicxml+xml"
    assert b'id="P1-pg1-m1-v1-e1"' in response.content


def test_score_musicxml_stays_available_after_the_review_is_finished(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=JobState.REVIEWED)

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 1})

    assert response.status_code == HTTPStatus.OK


def test_score_musicxml_of_an_unknown_version_answers_not_found(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 2})

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND


def test_score_musicxml_without_a_version_is_an_invalid_request(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST


def test_score_musicxml_of_a_job_still_being_read_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 1})

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT
