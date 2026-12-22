"""The review routes: review state, page images and the score as MusicXML."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.review import ReviewStateResponse, SuggestedActionKind
from app.core.config import AppSettings
from app.domain.errors import ErrorCode
from app.domain.jobs.job import JobState
from app.domain.review.pre_correction import pre_correct_bars
from app.main import create_app
from tests.integration.api.stored_jobs import (
    FIRST_PAGE_PNG,
    SECOND_PAGE_PNG,
    StoredJobs,
    read_error_code,
)
from tests.sample_scores import score_with_a_short_middle_measure, smallest_score

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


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


def test_review_state_lists_corrected_notes_until_the_user_decides(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = stored_jobs.create_job_ready_for_review(score=corrected_score)

    review_state = client.get(f"/api/v1/jobs/{job.id}/review").json()
    issue = next(
        issue for issue in review_state["open_issues"] if issue["check_name"] == "measure_duration"
    )
    decision = {"issue_id": issue["issue_id"], "kind": "keep", "score_version": 1}
    state_after_keep = client.post(f"/api/v1/jobs/{job.id}/decisions", json=decision).json()

    assert review_state["corrected_element_ids"] != []
    assert state_after_keep["corrected_element_ids"] == []
