from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest

NOTE_ID = "P1-pg1-m1-v1-e1"
REST_ID = "P1-pg1-m1-v1-e2"
QUARTER = {"note_value": "quarter", "dots": 0}
NOTE = {
    "kind": "note",
    "pitch": {"step": "C", "alteration": 0, "octave": 4},
    "duration": QUARTER,
    "tied_to_next": True,
}
REST = {"kind": "rest", "duration": QUARTER, "is_full_measure": False}


def _job_client(*, app_settings: AppSettings, stored_jobs: StoredJobs) -> tuple[TestClient, str]:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    return TestClient(create_app(settings=app_settings)), f"/api/v1/jobs/{job.id}"


def _set_staccato(*, client: TestClient, job_path: str, element_id: str) -> int:
    change = {
        "element_id": element_id,
        "score_version": 1,
        "expected": NOTE if element_id == NOTE_ID else REST,
        "expected_articulations": [],
        "articulations": ["staccato"],
    }
    return client.post(f"{job_path}/note-articulations", json=change).status_code


def test_a_new_articulation_is_in_the_score_and_the_history(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    client, job_path = _job_client(app_settings=app_settings, stored_jobs=stored_jobs)

    status = _set_staccato(client=client, job_path=job_path, element_id=NOTE_ID)

    assert status == HTTPStatus.NO_CONTENT
    musicxml = client.get(f"{job_path}/score.musicxml?version=2").text
    assert "<staccato" in musicxml
    newest = client.get(f"{job_path}/history").json()["entries"][0]
    assert newest["changes"][0]["after"][0]["articulations"] == ["staccato"]


def test_a_changed_articulation_can_be_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    client, job_path = _job_client(app_settings=app_settings, stored_jobs=stored_jobs)
    _set_staccato(client=client, job_path=job_path, element_id=NOTE_ID)

    undone = client.post(f"{job_path}/note-corrections/undo", json={"score_version": 2}).json()

    assert (undone["undone_articulations"], undone["restored_articulations"]) == (["staccato"], [])


def test_a_rest_takes_no_staccato(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    client, job_path = _job_client(app_settings=app_settings, stored_jobs=stored_jobs)

    status = _set_staccato(client=client, job_path=job_path, element_id=REST_ID)

    assert status == HTTPStatus.UNPROCESSABLE_ENTITY
