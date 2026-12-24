"""The page retry route: queue a failed page to be read again by the worker."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.jobs import (
    JobResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
    JobState,
    PageStatus,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.main import (
    create_app,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
)
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_scores import score_with_a_tie_into_a_rest

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"
READ_PAGE_NUMBER = 1
FAILED_PAGE_NUMBER = 2


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def retry_url(*, job_id: object, page_number: int) -> str:
    return f"{JOBS_URL}/{job_id}/pages/{page_number}/retry"


def stored_page_status(*, stored_jobs: StoredJobs, job: Job, page_number: int) -> PageStatus:
    with stored_jobs.session_factory() as session:
        page = PageKey(job_id=job.id, page_number=page_number)
        return PageRepository(session=session).get_page(page).status


def test_retrying_a_failed_page_queues_it_and_the_job_waits_for_it(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.post(retry_url(job_id=job.id, page_number=FAILED_PAGE_NUMBER))

    assert response.status_code == HTTPStatus.ACCEPTED
    job_response = JobResponse.model_validate_json(response.content)
    assert job_response.state is JobState.RETRYING_PAGE
    retried_page = job_response.pages[FAILED_PAGE_NUMBER - 1]
    assert retried_page.status is PageStatus.RETRY_QUEUED
    assert retried_page.failure_reason is None


def test_a_page_that_was_read_cannot_be_retried_and_nothing_changes(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.post(retry_url(job_id=job.id, page_number=READ_PAGE_NUMBER))

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.PAGE_NOT_FAILED
    job_response = JobResponse.model_validate_json(client.get(f"{JOBS_URL}/{job.id}").content)
    assert job_response.state is JobState.READY_FOR_REVIEW


def test_a_second_retry_while_the_first_runs_is_a_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client.post(retry_url(job_id=job.id, page_number=FAILED_PAGE_NUMBER))

    response = client.post(retry_url(job_id=job.id, page_number=FAILED_PAGE_NUMBER))

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_a_reviewed_job_cannot_retry_a_page(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    stored_jobs.set_job_state(job=job, state=JobState.REVIEWED)

    response = client.post(retry_url(job_id=job.id, page_number=FAILED_PAGE_NUMBER))

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT
    page_status = stored_page_status(
        stored_jobs=stored_jobs, job=job, page_number=FAILED_PAGE_NUMBER
    )
    assert page_status is PageStatus.FAILED


def test_an_unknown_page_is_not_found_and_the_job_stays_in_review(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.post(retry_url(job_id=job.id, page_number=3))

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND
    job_response = JobResponse.model_validate_json(client.get(f"{JOBS_URL}/{job.id}").content)
    assert job_response.state is JobState.READY_FOR_REVIEW


def test_an_unknown_job_is_not_found(client: TestClient) -> None:
    response = client.post(retry_url(job_id=UNKNOWN_JOB_ID, page_number=FAILED_PAGE_NUMBER))

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_page_number_zero_is_an_invalid_request(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    response = client.post(retry_url(job_id=job.id, page_number=0))

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST
