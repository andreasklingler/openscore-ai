from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.integration.api.test_automatic_corrections_api import job_with_a_key_slip
from tests.support.sample_scores import score_with_a_tie_into_a_rest

NOTE_ID = "P1-pg1-m1-v1-e1"


def _reading(step: str) -> dict[str, object]:
    pitch = {"step": step, "alteration": 0, "octave": 4}
    duration = {"note_value": "quarter", "dots": 0}
    return {"kind": "note", "pitch": pitch, "duration": duration, "tied_to_next": True}


def test_a_change_and_its_undo_are_both_kept(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    correction = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": _reading("D"),
    }
    client.post(f"/api/v1/jobs/{job.id}/note-corrections", json=correction)
    client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2})

    entries = client.get(f"/api/v1/jobs/{job.id}/history").json()["entries"]

    assert [(entry["version"], entry["author"]) for entry in entries] == [(3, "undo"), (2, "user")]
    change = entries[1]["changes"][0]
    assert (change["part_name"], change["bar_name"]) == ("Melody", "1")
    steps = [change[side][0]["reading"]["pitch"]["step"] for side in ("before", "after")]
    assert steps == ["C", "D"]


def test_a_put_back_bar_reads_as_before_and_can_be_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    base = f"/api/v1/jobs/{job.id}"
    correction = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": _reading("D"),
    }
    client.post(f"{base}/note-corrections", json=correction)
    voice_id = client.get(f"{base}/history").json()["entries"][0]["changes"][0]["voice_id"]
    put_back = {"voice_id": voice_id, "changed_in_version": 2, "score_version": 2}

    response = client.post(f"{base}/history/put-back", json=put_back)
    repeated = client.post(f"{base}/history/put-back", json={**put_back, "score_version": 3})
    undone = client.post(f"{base}/note-corrections/undo", json={"score_version": 3})

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert repeated.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert undone.json()["kind"] == "put_back"
    entries = client.get(f"{base}/history").json()["entries"]
    after = [entry["changes"][0]["after"][0]["reading"]["pitch"]["step"] for entry in entries]
    assert after == ["D", "C", "D"]


def test_an_automatic_change_is_listed_first_and_can_be_put_back(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = job_with_a_key_slip(stored_jobs)
    client = TestClient(create_app(settings=app_settings))
    base = f"/api/v1/jobs/{job.id}"

    (entry,) = client.get(f"{base}/history").json()["entries"]
    voice_id = entry["changes"][0]["voice_id"]
    put_back = {"voice_id": voice_id, "changed_in_version": entry["version"], "score_version": 1}
    response = client.post(f"{base}/history/put-back", json=put_back)

    assert (entry["author"], entry["version"]) == ("automatic", 2)
    assert response.status_code == HTTPStatus.NO_CONTENT
    (change,) = client.get(f"{base}/history").json()["entries"]
    assert change["author"] == "user"
    assert change["changes"][0]["before"] == entry["changes"][0]["after"]
    assert change["changes"][0]["after"] == entry["changes"][0]["before"]


def test_undoing_a_put_back_brings_back_the_slur_to_an_inserted_note(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    base = f"/api/v1/jobs/{job.id}"
    insertion = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "content": _reading("E"),
    }
    client.post(f"{base}/note-insertions", json=insertion)
    voice_id = client.get(f"{base}/history").json()["entries"][0]["changes"][0]["voice_id"]
    inserted_id = client.get(f"{base}/note-places?version=2").json()["notes"][1]["element_id"]
    slur = {
        "element_id": NOTE_ID,
        "score_version": 2,
        "expected": _reading("C"),
        "spanner_kind": "slur",
        "expected_end_element_id": None,
        "end_element_id": inserted_id,
    }
    client.post(f"{base}/note-spanners", json=slur)
    put_back = {"voice_id": voice_id, "changed_in_version": 2, "score_version": 3}
    client.post(f"{base}/history/put-back", json=put_back)

    client.post(f"{base}/note-corrections/undo", json={"score_version": 4})
    shown = client.get(f"{base}/note-places?version=5").json()["notes"][0]["spanners"]
    second = client.post(f"{base}/note-corrections/undo", json={"score_version": 5})

    assert shown == [{"kind": "slur", "end_element_id": inserted_id}]
    assert second.status_code == HTTPStatus.OK
