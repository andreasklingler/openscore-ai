from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import (
    score_with_a_slurred_chord,
    score_with_a_tie_between_two_notes,
    score_with_a_tie_into_a_rest,
)

NOTE_ID = "P1-pg1-m1-v1-e1"
REST_ID = "P1-pg1-m1-v1-e2"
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


def _score_musicxml(*, client: TestClient, job_id: object, version: int) -> str:
    musicxml = client.get(f"/api/v1/jobs/{job_id}/score.musicxml?version={version}").text
    return musicxml[musicxml.index("<part-list") :]


def test_a_removed_note_comes_back_with_an_undo(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    removal = {"element_id": NOTE_ID, "score_version": 1, "expected": _reading("C")}

    removed = client.post(f"/api/v1/jobs/{job.id}/note-removals", json=removal)
    undone = client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2})

    assert (removed.status_code, undone.json()["kind"]) == (HTTPStatus.NO_CONTENT, "removed")
    before = _score_musicxml(client=client, job_id=job.id, version=1)
    assert _score_musicxml(client=client, job_id=job.id, version=3) == before


def test_an_inserted_note_goes_with_an_undo(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    insertion = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "content": _reading("E"),
    }

    inserted = client.post(f"/api/v1/jobs/{job.id}/note-insertions", json=insertion)
    with_the_note = _score_musicxml(client=client, job_id=job.id, version=2)
    undone = client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2})

    assert inserted.status_code == HTTPStatus.NO_CONTENT
    assert "<step>E</step>" in with_the_note
    assert undone.json()["content"]["pitch"]["step"] == "E"
    assert "<step>E</step>" not in _score_musicxml(client=client, job_id=job.id, version=3)


def test_a_redone_insertion_has_the_same_id(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}/note-insertions"
    insertion = {"element_id": NOTE_ID, "expected": _reading("C"), "content": _reading("E")}
    client.post(path, json={**insertion, "score_version": 1})
    client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2})

    client.post(path, json={**insertion, "score_version": 3})

    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=4").json()["notes"]
    assert f"{NOTE_ID[:-3]}-own1" in [place["element_id"] for place in places]


def test_the_only_note_of_a_bar_stays(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}/note-removals"
    removal = {"element_id": NOTE_ID, "score_version": 1, "expected": _reading("C")}
    client.post(path, json=removal)
    rest = {
        "kind": "rest",
        "duration": _reading("C")["duration"],
        "is_full_measure": False,
    }
    last_one = {"element_id": f"{NOTE_ID[:-1]}2", "score_version": 2, "expected": rest}

    response = client.post(path, json=last_one)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_marked_mistake_of_the_sheet_stays_until_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}/sheet-mistakes"
    mistake = {"element_id": NOTE_ID, "score_version": 1, "expected": _reading("C")}

    client.post(path, json=mistake)
    second = client.post(path, json={**mistake, "score_version": 2})
    assert second.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    marked = client.get(path).json()["element_ids"]
    undone = client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2})

    assert (marked, undone.json()["kind"]) == ([NOTE_ID], "marked")
    assert client.get(path).json()["element_ids"] == []


def test_a_changed_syllable_can_be_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_syllable": "",
        "syllable": "Ky-",
    }

    changed = client.post(f"/api/v1/jobs/{job.id}/note-syllables", json=change)
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (undone["undone_syllable"], undone["restored_syllable"]) == ("Ky-", "")


def _status_of_syllable_change(*, stored_jobs: StoredJobs, client: TestClient, note: str) -> int:
    """Send "Ky-" for a note or rest that has no syllable, naming "la" as seen on the note."""
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    rest = {"kind": "rest", "duration": QUARTER, "is_full_measure": False}
    change = {
        "element_id": note,
        "score_version": 1,
        "expected": _reading("C") if note == NOTE_ID else rest,
        "expected_syllable": "la" if note == NOTE_ID else "",
        "syllable": "Ky-",
    }
    return client.post(f"/api/v1/jobs/{job.id}/note-syllables", json=change).status_code


def test_a_syllable_that_changed_meanwhile_is_not_overwritten(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    client = TestClient(create_app(settings=app_settings))

    status = _status_of_syllable_change(stored_jobs=stored_jobs, client=client, note=NOTE_ID)

    assert status == HTTPStatus.CONFLICT


def test_a_rest_takes_no_syllable(app_settings: AppSettings, stored_jobs: StoredJobs) -> None:
    client = TestClient(create_app(settings=app_settings))

    status = _status_of_syllable_change(stored_jobs=stored_jobs, client=client, note=REST_ID)

    assert status == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_syllable_of_the_second_verse_is_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "verse_number": 2,
        "expected_syllable": "",
        "syllable": "lux",
    }

    client.post(f"/api/v1/jobs/{job.id}/note-syllables", json=change)
    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=2").json()["notes"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()

    assert (places[0]["syllable"], places[0]["further_syllables"]) == ("", ["lux"])
    assert (undone["verse_number"], undone["undone_syllable"]) == (2, "lux")


def test_a_dynamic_is_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_dynamic": None,
        "dynamic": "mf",
    }
    places_path = f"/api/v1/jobs/{job.id}/note-places"

    changed = client.post(f"/api/v1/jobs/{job.id}/note-dynamics", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["dynamic"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = client.get(f"{places_path}?version=3").json()["notes"][0]["dynamic"]

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (shown, restored) == ("mf", None)
    assert (undone["undone_dynamic"], undone["restored_dynamic"]) == ("mf", None)


def test_a_dynamic_that_changed_meanwhile_is_not_overwritten(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_dynamic": "p",
        "dynamic": "f",
    }

    refused = client.post(f"/api/v1/jobs/{job.id}/note-dynamics", json=change)

    assert refused.status_code == HTTPStatus.CONFLICT


def test_a_removed_dynamic_comes_back_with_an_undo(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {"element_id": NOTE_ID, "expected": _reading("C")}
    path = f"/api/v1/jobs/{job.id}/note-dynamics"
    added = {**change, "score_version": 1, "expected_dynamic": None, "dynamic": "p"}
    removed = {**change, "score_version": 2, "expected_dynamic": "p", "dynamic": None}

    client.post(path, json=added)
    client.post(path, json=removed)
    client.post(f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 3})

    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=4").json()["notes"]
    assert places[0]["dynamic"] == "p"


def test_words_are_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_words": "",
        "words": "  Langsam ",
    }
    places_path = f"/api/v1/jobs/{job.id}/note-places"

    changed = client.post(f"/api/v1/jobs/{job.id}/note-words", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["words"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = client.get(f"{places_path}?version=3").json()["notes"][0]["words"]

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (shown, restored) == ("Langsam", "")
    assert (undone["undone_words"], undone["restored_words"]) == ("Langsam", "")


def test_words_that_changed_meanwhile_are_not_overwritten(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_words": "rit.",
        "words": "a tempo",
    }

    refused = client.post(f"/api/v1/jobs/{job.id}/note-words", json=change)

    assert refused.status_code == HTTPStatus.CONFLICT


def test_repeat_signs_are_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    none: dict[str, bool | list[int]] = {
        "starts_repeat": False,
        "ends_repeat": False,
        "ending_numbers": [],
    }
    ending = {"starts_repeat": False, "ends_repeat": True, "ending_numbers": [1]}
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_repeat_marks": none,
        "repeat_marks": ending,
    }
    places_path = f"/api/v1/jobs/{job.id}/note-places"

    changed = client.post(f"/api/v1/jobs/{job.id}/note-repeat-signs", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["repeat_marks"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = client.get(f"{places_path}?version=3").json()["notes"][0]["repeat_marks"]

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (shown, restored) == (ending, none)
    assert (undone["undone_repeat_marks"], undone["restored_repeat_marks"]) == (ending, none)


@pytest.mark.parametrize("ending_numbers", [[0], [1, 1]])
def test_an_ending_that_cannot_be_is_refused(
    app_settings: AppSettings, stored_jobs: StoredJobs, ending_numbers: list[int]
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    none: dict[str, bool | list[int]] = {
        "starts_repeat": False,
        "ends_repeat": False,
        "ending_numbers": [],
    }
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_repeat_marks": none,
        "repeat_marks": {**none, "ending_numbers": ending_numbers},
    }

    refused = client.post(f"/api/v1/jobs/{job.id}/note-repeat-signs", json=change)

    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_time_signature_is_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    places_path = f"/api/v1/jobs/{job.id}/note-places"
    before = client.get(f"{places_path}?version=1").json()["notes"][0]["time_signature"]
    three_four = {"beats": 3, "beat_unit": 4}
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_time_signature": before,
        "time_signature": three_four,
    }

    changed = client.post(f"/api/v1/jobs/{job.id}/note-time-signature", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["time_signature"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = client.get(f"{places_path}?version=3").json()["notes"][0]["time_signature"]

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (shown, restored) == (three_four, before)
    assert (undone["undone_time_signature"], undone["restored_time_signature"]) == (
        three_four,
        before,
    )


def test_a_key_signature_is_saved_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    places_path = f"/api/v1/jobs/{job.id}/note-places"
    before = client.get(f"{places_path}?version=1").json()["notes"][0]["key_fifths"]
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "expected_key_fifths": before,
        "key_fifths": 2,
    }

    changed = client.post(f"/api/v1/jobs/{job.id}/note-key-signature", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["key_fifths"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = client.get(f"{places_path}?version=3").json()["notes"][0]["key_fifths"]

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert (shown, restored) == (2, before)
    assert (undone["undone_key_fifths"], undone["restored_key_fifths"]) == (2, before)


def test_a_bar_is_added_saved_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    places_path = f"/api/v1/jobs/{job.id}/note-places"
    before = len(client.get(f"{places_path}?version=1").json()["notes"])
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "action": "insert_after",
    }

    changed = client.post(f"/api/v1/jobs/{job.id}/note-bars", json=change)
    shown = len(client.get(f"{places_path}?version=2").json()["notes"])
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()
    restored = len(client.get(f"{places_path}?version=3").json()["notes"])

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert shown > before
    assert restored == before
    assert (undone["kind"], undone["action"]) == ("bars", "insert_after")


def test_a_slur_is_added_shown_and_undone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "spanner_kind": "slur",
        "expected_end_element_id": None,
        "end_element_id": REST_ID,
    }
    places_path = f"/api/v1/jobs/{job.id}/note-places"

    changed = client.post(f"/api/v1/jobs/{job.id}/note-spanners", json=change)
    shown = client.get(f"{places_path}?version=2").json()["notes"][0]["spanners"]
    undone = client.post(
        f"/api/v1/jobs/{job.id}/note-corrections/undo", json={"score_version": 2}
    ).json()

    assert changed.status_code == HTTPStatus.NO_CONTENT
    assert shown == [{"kind": "slur", "end_element_id": REST_ID}]
    assert (undone["undone_end_element_id"], undone["restored_end_element_id"]) == (REST_ID, None)


def test_a_slur_cannot_end_on_its_own_note(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    change = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "spanner_kind": "slur",
        "expected_end_element_id": None,
        "end_element_id": NOTE_ID,
    }

    refused = client.post(f"/api/v1/jobs/{job.id}/note-spanners", json=change)

    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_undoing_a_removal_brings_back_the_slur_to_the_removed_note(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}"
    slur = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "spanner_kind": "slur",
        "expected_end_element_id": None,
        "end_element_id": REST_ID,
    }
    rest = {
        "kind": "rest",
        "duration": {"note_value": "quarter", "dots": 0, "tuplet": None},
        "is_full_measure": False,
    }
    removal = {"element_id": REST_ID, "score_version": 2, "expected": rest}
    client.post(f"{path}/note-spanners", json=slur)
    client.post(f"{path}/note-removals", json=removal)

    client.post(f"{path}/note-corrections/undo", json={"score_version": 3})
    shown = client.get(f"{path}/note-places?version=4").json()["notes"][0]["spanners"]
    second = client.post(f"{path}/note-corrections/undo", json={"score_version": 4})

    assert shown == [{"kind": "slur", "end_element_id": REST_ID}]
    assert second.status_code == HTTPStatus.OK


def test_a_new_pitch_goes_to_the_tied_note_too(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_between_two_notes())
    client = TestClient(create_app(settings=app_settings))
    correction = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": _reading("D"),
    }
    path = f"/api/v1/jobs/{job.id}"

    client.post(f"{path}/note-corrections", json=correction)

    places = client.get(f"{path}/note-places?version=2").json()["notes"]
    assert [place["reading"]["pitch"]["step"] for place in places] == ["D", "D"]


def test_a_removed_chord_note_leaves_its_slur_to_the_other_note_until_the_undo(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_slurred_chord())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}"
    removed_note = {**_reading("C"), "tied_to_next": False}
    removal = {"element_id": f"{NOTE_ID}-n1", "score_version": 1, "expected": removed_note}
    slur = {"kind": "slur", "end_element_id": REST_ID}

    client.post(f"{path}/note-removals", json=removal)
    left = client.get(f"{path}/note-places?version=2").json()["notes"]
    client.post(f"{path}/note-corrections/undo", json={"score_version": 2})
    restored = client.get(f"{path}/note-places?version=3").json()["notes"]

    assert [note["element_id"] for note in left] == [f"{NOTE_ID}-n2", REST_ID]
    assert left[0]["spanners"] == [slur]
    assert [note["spanners"] for note in restored[:2]] == [[slur], [slur]]


def test_a_tie_into_a_removed_note_goes_with_it(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_between_two_notes())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}"
    second_note = {**_reading("C"), "tied_to_next": False}
    removal = {"element_id": REST_ID, "score_version": 1, "expected": second_note}

    client.post(f"{path}/note-removals", json=removal)

    places = client.get(f"{path}/note-places?version=2").json()["notes"]
    assert [place["reading"]["tied_to_next"] for place in places] == [False]


def test_a_new_pitch_with_the_tie_removed_leaves_the_next_note_alone(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_between_two_notes())
    client = TestClient(create_app(settings=app_settings))
    correction = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "replacement": {**_reading("D"), "tied_to_next": False},
    }
    path = f"/api/v1/jobs/{job.id}"

    client.post(f"{path}/note-corrections", json=correction)

    places = client.get(f"{path}/note-places?version=2").json()["notes"]
    assert [place["reading"]["pitch"]["step"] for place in places] == ["D", "C"]


def test_a_note_added_to_a_note_makes_a_chord_until_the_undo(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))
    path = f"/api/v1/jobs/{job.id}"
    addition = {
        "element_id": NOTE_ID,
        "score_version": 1,
        "expected": _reading("C"),
        "pitch": {"step": "E", "alteration": 0, "octave": 4},
    }

    added = client.post(f"{path}/chord-notes", json=addition)
    chord = client.get(f"{path}/note-places?version=2").json()["notes"]
    repeated = client.post(f"{path}/chord-notes", json={**addition, "score_version": 2})
    undone = client.post(f"{path}/note-corrections/undo", json={"score_version": 2}).json()

    assert added.status_code == HTTPStatus.NO_CONTENT
    assert [note["element_id"] for note in chord] == [NOTE_ID, f"{NOTE_ID}-n1", REST_ID]
    assert repeated.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert (undone["kind"], undone["pitch"]["step"]) == ("chord_note", "E")
