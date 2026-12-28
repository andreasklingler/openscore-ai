from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest


def test_each_read_note_and_rest_has_its_place_on_the_page(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    response = client.get(f"/api/v1/jobs/{job.id}/note-places?version=1")

    assert response.status_code == HTTPStatus.OK
    places = response.json()["notes"]
    assert [(place["element_id"], place["page_number"]) for place in places] == [
        ("P1-pg1-m1-v1-e1", 1),
        ("P1-pg1-m1-v1-e2", 1),
    ]
