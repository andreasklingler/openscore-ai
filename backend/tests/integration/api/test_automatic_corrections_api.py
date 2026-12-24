"""Automatic corrections in the review state, the score render, the export and an undo."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.review import (
    ReviewIssueResponse,
    ReviewStateResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.job import (
    Job,
)
from app.domain.score.basics.signatures import (
    KeySignature,
)
from app.main import (
    create_app,
)
from tests.integration.api.stored_jobs import StoredJobs
from tests.unit.domain.review.corrections.test_page_key_slip import two_pages

JOBS_URL = "/api/v1/jobs"
SLIP_ISSUE_ID = "page_key_slip:whole score:page2"
FLAT = b"<alter>-1</alter>"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def job_with_a_key_slip(stored_jobs: StoredJobs) -> Job:
    """Page 2 was read with two flats, so its E is read as E flat."""
    sharp = KeySignature(fifths=1)
    return stored_jobs.create_job_ready_for_review(score=two_pages(trumpet_keys=(sharp, sharp)))


def slip_issue(review_state: ReviewStateResponse) -> ReviewIssueResponse:
    (issue,) = [issue for issue in review_state.open_issues if issue.check_name == "page_key_slip"]
    return issue


def review_of(*, client: TestClient, job: Job) -> ReviewStateResponse:
    response = client.get(f"{JOBS_URL}/{job.id}/review")
    return ReviewStateResponse.model_validate_json(response.content)


def rendered_musicxml(*, client: TestClient, job: Job, version: int) -> bytes:
    return client.get(f"{JOBS_URL}/{job.id}/score.musicxml?version={version}").content


def test_a_key_slip_is_listed_as_handled_and_corrected_in_the_render(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = job_with_a_key_slip(stored_jobs)

    issue = slip_issue(review_of(client=client, job=job))

    assert issue.issue_id == SLIP_ISSUE_ID
    assert issue.is_handled_automatically
    assert issue.undo_fix_index == 0
    assert FLAT not in rendered_musicxml(client=client, job=job, version=1)


def test_the_export_holds_the_corrected_score(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = job_with_a_key_slip(stored_jobs)
    client.post(f"{JOBS_URL}/{job.id}/review/finish")

    response = client.get(f"{JOBS_URL}/{job.id}/export/musicxml")

    assert response.status_code == HTTPStatus.OK
    assert FLAT not in response.content


def test_undoing_a_correction_brings_back_what_was_read(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = job_with_a_key_slip(stored_jobs)
    decision = {"issue_id": SLIP_ISSUE_ID, "kind": "accept", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert SLIP_ISSUE_ID not in [issue.issue_id for issue in review_state.open_issues]
    assert FLAT in rendered_musicxml(client=client, job=job, version=review_state.score_version)
