"""The review routes: review state, page images and the score as MusicXML."""

from dataclasses import replace
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.review import ReviewStateResponse, SuggestedActionKind
from app.core.config import AppSettings
from app.domain.jobs.job import JobState
from app.domain.score.basics.provenance import BoundingBox
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode
from app.domain.sheet.layout import BarLinePosition, PageLayout, StaffLayout, SystemLayout
from app.main import create_app
from app.storage.repositories.page_repository import PageKey, PageRepository
from tests.integration.api.stored_jobs import (
    SECOND_PAGE_PNG,
    StoredJobs,
    read_error_code,
)
from tests.support.sample_scores import smallest_score
from tests.unit.domain.review.rule_checks.score_builders import full_measure, score_of

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"


def score_with_two_bars_in_one_system() -> Score:
    measures: list[Measure] = []
    for index in range(2):
        template = full_measure(index)
        provenance = replace(
            template.provenance,
            system_number=1,
            bounding_box=BoundingBox(x0=0.3 * index, y0=0.1, x1=0.3 * index + 0.2, y1=0.2),
        )
        measures.append(replace(template, provenance=provenance))
    return score_of(*measures)


def layout_of_three_bars() -> PageLayout:
    staves = tuple(
        StaffLayout(
            staff_number=number,
            box=BoundingBox(x0=0.0, y0=0.1 * number, x1=1.0, y1=0.1 * number + 0.05),
            bar_lines=tuple(
                BarLinePosition(
                    box=BoundingBox(
                        x0=place - 0.01, y0=0.1 * number, x1=place, y1=0.1 * number + 0.05
                    ),
                    is_joined_to_staff_below=False,
                )
                for place in (0.3, 0.6, 1.0)
            ),
            ends_with_bar_line=True,
        )
        for number in (1, 2)
    )
    system = SystemLayout(system_number=1, staves=staves)
    return PageLayout(systems=(system,), bar_lines_were_searched=True)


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


def test_review_state_uses_the_latest_score_version(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.save_next_version(job=job, score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    assert ReviewStateResponse.model_validate_json(response.content).score_version == 2


def test_review_state_of_a_job_still_being_read_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_page_image_returns_the_stored_png(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.TRANSCRIBING)

    response = client.get(f"{JOBS_URL}/{job.id}/pages/2/image")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "image/png"
    assert response.content == SECOND_PAGE_PNG


def test_score_musicxml_returns_the_requested_version_with_element_ids(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 1})

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/vnd.recordare.musicxml+xml"
    assert b'id="P1-pg1-m1-v1-e1"' in response.content


def test_score_musicxml_of_an_unknown_version_answers_not_found(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.get(f"{JOBS_URL}/{job.id}/score.musicxml", params={"version": 2})

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND


def test_review_state_checks_the_score_against_the_stored_page_layout(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = score_with_two_bars_in_one_system()
    job = stored_jobs.create_job_ready_for_review(score=score)
    with stored_jobs.session_factory() as session:
        PageRepository(session=session).save_page_layout(
            page=PageKey(job_id=job.id, page_number=1), page_layout=layout_of_three_bars()
        )
        session.commit()

    review_state = client.get(f"{JOBS_URL}/{job.id}/review").json()

    check_names = [issue["check_name"] for issue in review_state["open_issues"]]
    assert "measure_count" in check_names
