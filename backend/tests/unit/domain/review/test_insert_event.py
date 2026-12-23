import pytest

from app.domain.review.apply_fix import StaleEditError, apply_score_edit
from app.domain.review.edits import InsertEvent
from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_and_rests_of_event
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import NoteReading
from app.domain.score.score import Score
from app.storage.stored_score_edit import (
    edits_from_stored_accepted_edits,
    stored_accepted_edits_from_edits,
    stored_accepted_edits_from_json,
)
from tests.sample_part_scores import QUARTER, PartNotes, score_of_parts

MEASURE_ID = ElementId("P1-pg1-m1")
NEW_ID = ElementId("P1-pg1-m1-v1-e9")


def insert_after(previous_element_id: str | None) -> InsertEvent:
    pitch = Pitch(step=Step.B, alteration=0, octave=4)
    return InsertEvent(
        element_id=MEASURE_ID,
        voice_number=1,
        event_id=NEW_ID,
        previous_element_id=None if previous_element_id is None else ElementId(previous_element_id),
        content=NoteReading(pitch=pitch, duration=QUARTER, tied_to_next=False),
    )


def two_note_score() -> Score:
    return score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CD",)))


def ids_of_first_measure(score: Score) -> list[str]:
    return [
        element.element_id
        for event in score.parts[0].measures[0].voices[0].events
        for element in notes_and_rests_of_event(event)
    ]


@pytest.mark.parametrize(
    ("previous", "expected"),
    [
        (None, ["e9", "e1", "e2"]),
        ("P1-pg1-m1-v1-e1", ["e1", "e9", "e2"]),
        ("P1-pg1-m1-v1-e2", ["e1", "e2", "e9"]),
    ],
)
def test_the_new_note_follows_the_named_one(previous: str | None, expected: list[str]) -> None:
    edited = apply_score_edit(score=two_note_score(), edit=insert_after(previous))

    assert ids_of_first_measure(edited) == [f"P1-pg1-m1-v1-{suffix}" for suffix in expected]


def test_an_insert_behind_a_note_that_is_gone_is_stale() -> None:
    with pytest.raises(StaleEditError):
        apply_score_edit(score=two_note_score(), edit=insert_after("P1-pg1-m1-v1-e7"))


def test_an_insert_applied_twice_is_stale() -> None:
    edited = apply_score_edit(score=two_note_score(), edit=insert_after(None))

    with pytest.raises(StaleEditError):
        apply_score_edit(score=edited, edit=insert_after(None))


@pytest.mark.parametrize("previous", [None, "P1-pg1-m1-v1-e1"])
def test_insert_edits_survive_the_way_through_json(previous: str | None) -> None:
    edits = (insert_after(previous),)
    json_text = stored_accepted_edits_from_edits(edits).model_dump_json()

    restored = edits_from_stored_accepted_edits(stored_accepted_edits_from_json(json_text))

    assert restored == edits
