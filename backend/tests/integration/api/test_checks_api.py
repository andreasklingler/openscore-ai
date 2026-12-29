from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest

FIRST_BAR = {"bar_indices": [0], "part_ids": []}


def test_the_estimate_counts_the_doubtful_bars_without_calling_the_ai(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    response = client.post(f"/api/v1/jobs/{job.id}/checks/estimate", json=FIRST_BAR)

    assert response.json() == {"bar_count": 1, "cost_usd": None, "is_ai_enabled": False}


def test_a_check_is_refused_while_the_ai_is_off(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    response = client.post(f"/api/v1/jobs/{job.id}/checks", json=FIRST_BAR)
    checks = client.get(f"/api/v1/jobs/{job.id}/checks").json()

    assert response.status_code == HTTPStatus.CONFLICT
    assert checks == {"progress": None, "proposals": [], "dropped_count": 0}


def test_cancelling_and_answering_nothing_is_fine(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    unknown = {"proposal_ids": [1]}

    statuses = (
        client.post(f"/api/v1/jobs/{job.id}/checks/cancel").status_code,
        client.post(f"/api/v1/jobs/{job.id}/proposals/accept", json=unknown).status_code,
        client.post(f"/api/v1/jobs/{job.id}/proposals/reject", json=unknown).status_code,
    )

    assert statuses == (HTTPStatus.NO_CONTENT,) * 3


def test_a_request_cannot_both_compare_and_tell(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    fact = {"statement": "The key is D major.", "same_as_bar_index": None}
    both = {**FIRST_BAR, "sheet_source_number": 2, "fact": fact}

    response = client.post(f"/api/v1/jobs/{job.id}/checks/estimate", json=both)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
