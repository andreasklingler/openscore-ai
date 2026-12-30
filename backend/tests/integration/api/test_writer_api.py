from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.jobs.job import Job
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest

QUARTER = {"note_value": "quarter", "dots": 0}


def _reading(step: str) -> dict[str, object]:
    pitch = {"step": step, "alteration": 0, "octave": 4}
    return {"kind": "note", "pitch": pitch, "duration": QUARTER, "tied_to_next": True}


def _job_of_writer(*, client: TestClient, stored_jobs: StoredJobs, writer: str) -> Job:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    body = {"writer": writer, "checks_habits": True}
    response = client.put(f"/api/v1/jobs/{job.id}/writer", json=body)
    assert response.status_code == HTTPStatus.NO_CONTENT
    return job


def _correct_c_to_d(*, client: TestClient, job: Job) -> None:
    body = {
        "element_id": "P1-pg1-m1-v1-e1",
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": _reading("D"),
    }
    response = client.post(f"/api/v1/jobs/{job.id}/note-corrections", json=body)
    assert response.status_code == HTTPStatus.NO_CONTENT


def test_three_corrections_in_other_pieces_of_the_writer_become_a_habit(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    client = TestClient(create_app(settings=app_settings))
    for _ in range(3):
        job = _job_of_writer(client=client, stored_jobs=stored_jobs, writer="Anna")
        _correct_c_to_d(client=client, job=job)
    new_job = _job_of_writer(client=client, stored_jobs=stored_jobs, writer=" Anna ")

    overview = client.get(f"/api/v1/jobs/{new_job.id}/writer").json()

    assert overview == {
        "writer": "Anna",
        "checks_habits": True,
        "known_writers": ["Anna"],
        "habits": ["Notes just below the staff have been read one step too low."],
    }


def test_a_blank_name_is_no_writer(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    client = TestClient(create_app(settings=app_settings))
    job = _job_of_writer(client=client, stored_jobs=stored_jobs, writer="  ")

    overview = client.get(f"/api/v1/jobs/{job.id}/writer").json()

    assert (overview["writer"], overview["habits"]) == (None, [])
