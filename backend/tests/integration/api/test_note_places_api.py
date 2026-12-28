from dataclasses import replace
from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.model.events import Note, Rest
from app.main import create_app
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_part_scores import PartNotes, score_of_parts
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


def test_a_rest_that_was_not_read_has_no_place(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    score = score_with_a_tie_into_a_rest()
    (part,) = score.parts
    (measure,) = part.measures
    (voice,) = measure.voices
    note, rest = voice.events
    assert isinstance(rest, Rest)
    padded_rest = replace(rest, provenance=replace(rest.provenance, origin=ProvenanceOrigin.PADDED))
    padded_voice = replace(voice, events=(note, padded_rest))
    padded_measure = replace(measure, voices=(padded_voice,))
    padded_score = replace(score, parts=(replace(part, measures=(padded_measure,)),))
    job = stored_jobs.create_job_ready_for_review(score=padded_score)
    client = TestClient(create_app(settings=app_settings))

    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=1").json()["notes"]

    assert [place["element_id"] for place in places] == ["P1-pg1-m1-v1-e1"]


def test_a_place_says_what_the_note_says(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    client = TestClient(create_app(settings=app_settings))

    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=1").json()["notes"]

    note, rest = places
    assert note["reading"]["pitch"] == {"step": "C", "alteration": 0, "octave": 4}
    assert (note["onset"], rest["onset"]) == (0.0, 0.25)
    assert note["staff_bar_id"] == rest["staff_bar_id"] == "P1-pg1-m1-s1"
    assert (note["is_tied"], note["is_in_chord"], rest["is_tied"]) == (True, False, False)


def test_a_tie_over_the_bar_line_is_marked_on_its_end(
    app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CDEF", "FEDC")))
    (part,) = score.parts
    first, second = part.measures
    (voice,) = first.voices
    last_note = voice.events[-1]
    assert isinstance(last_note, Note)
    tied = replace(voice, events=(*voice.events[:-1], replace(last_note, tied_to_next=True)))
    tied_part = replace(part, measures=(replace(first, voices=(tied,)), second))
    job = stored_jobs.create_job_ready_for_review(score=replace(score, parts=(tied_part,)))
    client = TestClient(create_app(settings=app_settings))

    places = client.get(f"/api/v1/jobs/{job.id}/note-places?version=1").json()["notes"]

    over_the_line = [p["element_id"] for p in places if p["is_tied_over_bar_line"]]
    assert over_the_line == ["P1-pg1-m2-v1-e1"]
    assert [p["is_tied"] for p in places] == [False, False, False, True, True] + [False] * 3
