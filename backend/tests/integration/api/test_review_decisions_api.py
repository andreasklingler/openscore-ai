"""The decision and finish routes: accept or keep one issue, and finish the review."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.jobs import JobResponse
from app.api.review import ReviewStateResponse
from app.core.config import AppSettings
from app.domain.jobs.job import Job, JobState
from app.domain.review.corrections.pre_correction import pre_correct_bars
from app.domain.score.basics.duration import NoteValue
from app.domain.score.model.events import Note
from app.domain.shared.errors import ErrorCode
from app.main import create_app
from app.storage.repositories.score_version_repository import ScoreVersionRepository
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_scores import (
    score_with_a_short_middle_measure,
    score_with_a_tie_into_a_rest,
    smallest_score,
)

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"
TIE_ISSUE_ID = "tie_target:P1-pg1-m1-v1-e1:tie"
# A low-confidence rest without alternative readings: the issue suggests no fix.
REST_ISSUE_ID = "low_confidence:P1-pg1-m1-v1-e1:confidence"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def keep_the_rest_issue(*, client: TestClient, job: Job) -> None:
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}
    client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)


def open_issue_ids(review_state: ReviewStateResponse) -> list[str]:
    return [issue.issue_id for issue in review_state.open_issues]


def test_accepting_a_fix_saves_the_next_version_and_hides_the_issue(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "accept", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.OK
    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 2
    assert review_state.decided_count == 1
    assert TIE_ISSUE_ID not in open_issue_ids(review_state)


def test_keeping_an_issue_hides_it_without_a_new_version(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 1
    assert review_state.decided_count == 1
    assert REST_ISSUE_ID not in open_issue_ids(review_state)


def test_decision_on_an_old_score_version_answers_score_version_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.save_next_version(job=job, score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.SCORE_VERSION_CONFLICT


def test_deciding_an_issue_twice_answers_issue_not_open(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    keep_the_rest_issue(client=client, job=job)
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.ISSUE_NOT_OPEN


def test_accepting_an_issue_without_a_fix_answers_no_suggested_fix(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "accept", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.NO_SUGGESTED_FIX


def test_finishing_the_review_marks_the_job_reviewed(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.post(f"{JOBS_URL}/{job.id}/review/finish")

    assert response.status_code == HTTPStatus.OK
    job_response = JobResponse.model_validate_json(response.content)
    assert job_response.state is JobState.REVIEWED
    assert len(job_response.pages) == 2


def test_decision_after_finishing_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    client.post(f"{JOBS_URL}/{job.id}/review/finish")
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_accepting_another_offered_fix_applies_that_one(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_short_middle_measure())
    review_url = f"{JOBS_URL}/{job.id}/review"
    review_state = ReviewStateResponse.model_validate_json(client.get(review_url).content)
    (issue,) = [
        issue for issue in review_state.open_issues if issue.check_name == "measure_duration"
    ]
    decision = {"issue_id": issue.issue_id, "kind": "accept", "score_version": 1, "fix_index": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.OK
    assert issue.fix_description == "Make the C4 quarter at position 1 a half"
    assert issue.other_fix_descriptions is not None
    assert issue.other_fix_descriptions[0] == "Make the C4 quarter at position 2 a half"
    with stored_jobs.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    second_note = saved_version.score.parts[0].measures[1].voices[0].events[1]
    assert isinstance(second_note, Note)
    assert second_note.duration.note_value == NoteValue.HALF


def test_restoring_what_was_read_is_not_corrected_or_flagged_again(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = stored_jobs.create_job_ready_for_review(score=score)
    review_url = f"{JOBS_URL}/{job.id}/review"
    review_state = ReviewStateResponse.model_validate_json(client.get(review_url).content)
    (issue,) = [
        issue for issue in review_state.open_issues if issue.check_name == "measure_duration"
    ]
    assert issue.other_fix_descriptions is not None
    decision = {
        "issue_id": issue.issue_id,
        "kind": "accept",
        "score_version": 1,
        "fix_index": len(issue.other_fix_descriptions),
    }

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 2
    assert issue.issue_id not in open_issue_ids(review_state)
    with stored_jobs.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    assert saved_version.score == score_with_a_short_middle_measure()
