from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest

NOTE_ID = "P1-pg1-m1-v1-e1"
QUARTER = {"note_value": "quarter", "dots": 0}


def _reading(step: str) -> dict[str, object]:
    pitch = {"step": step, "alteration": 0, "octave": 4}
    return {"kind": "note", "pitch": pitch, "duration": QUARTER, "tied_to_next": True}


def _correct_status(*, client: TestClient, job_id: object, seen_step: str) -> int:
    body = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading(seen_step),
        "replacement": _reading("D"),
    }
    return client.post(f"/api/v1/jobs/{job_id}/note-corrections", json=body).status_code


def test_a_correction_is_the_next_score_version(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    status = _correct_status(client=client, job_id=job.id, seen_step="C")

    assert status == HTTPStatus.NO_CONTENT
    review = client.get(f"/api/v1/jobs/{job.id}/review").json()
    assert (review["score_version"], review["decided_count"]) == (2, 0)
    musicxml = client.get(f"/api/v1/jobs/{job.id}/score.musicxml?version=2").text
    assert "<step>D</step>" in musicxml


def test_a_note_that_says_something_else_is_left_alone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    status = _correct_status(client=client, job_id=job.id, seen_step="E")

    assert status == HTTPStatus.CONFLICT
    assert client.get(f"/api/v1/jobs/{job.id}/review").json()["score_version"] == 1


def test_a_pitch_that_cannot_be_written_is_refused(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    impossible = _reading("D") | {"pitch": {"step": "D", "alteration": 9, "octave": 4}}
    body = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": impossible,
    }

    response = client.post(f"/api/v1/jobs/{job.id}/note-corrections", json=body)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_malformed_element_id_is_refused(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    body = {
        "element_id": "1",
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": _reading("D"),
    }

    response = client.post(f"/api/v1/jobs/{job.id}/note-corrections", json=body)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_an_undo_brings_the_note_back(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    _correct_status(client=client, job_id=job.id, seen_step="C")

    response = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json()["restored"]["pitch"]["step"] == "C"
    musicxml = client.get(f"/api/v1/jobs/{job.id}/score.musicxml?version=3").text
    assert "<step>D</step>" not in musicxml


def test_there_is_nothing_to_undo_twice(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    _correct_status(client=client, job_id=job.id, seen_step="C")
    path = f"/api/v1/jobs/{job.id}/note-corrections/undo"
    client.post(path, json={"score_version": 2})

    response = client.post(path, json={"score_version": 3})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_an_undo_keeps_the_correction_before_it(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    _correct_status(client=client, job_id=job.id, seen_step="C")
    second_change = {
        "element_id": NOTE_ID,
        "score_version": 2,
        "expected": _reading("D"),
        "replacement": _reading("E"),
    }
    client.post(f"/api/v1/jobs/{job.id}/note-corrections", json=second_change)

    response = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 3}
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json()["restored"]["pitch"]["step"] == "D"
