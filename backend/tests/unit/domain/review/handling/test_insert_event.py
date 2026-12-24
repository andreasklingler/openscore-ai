from dataclasses import replace

import pytest

from app.domain.review.handling.apply_fix import (
    StaleEditError,
    apply_score_edit,
)
from app.domain.review.model.edits import (
    InsertEvent,
    RestoreReadEvents,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
    RestReading,
)
from app.domain.score.model.events import (
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.score import (
    Score,
)
from tests.support.sample_part_scores import QUARTER, PartNotes, score_of_parts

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


def corrected_score() -> Score:
    """A voice read as C D E whose correction dropped E and appended a rest."""
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CDE",)))
    part = score.parts[0]
    measure = part.measures[0]
    voice = measure.voices[0]
    rest = Rest(
        element_id=ElementId("P1-pg1-m1-v1-fix1"),
        duration=QUARTER,
        provenance=measure.provenance,
    )
    corrected = replace(voice, events=(*voice.events[:2], rest), events_as_read=voice.events)
    measure = replace(measure, voices=(corrected,))
    return replace(score, parts=(replace(part, measures=(measure,)),))


@pytest.mark.parametrize(
    ("previous", "restored"),
    [
        ("P1-pg1-m1-v1-e1", ["e1", "e9", "e2", "e3"]),
        ("P1-pg1-m1-v1-fix1", ["e1", "e2", "e9", "e3"]),
        (None, ["e9", "e1", "e2", "e3"]),
    ],
)
def test_an_inserted_note_stays_when_the_correction_is_undone(
    previous: str | None, restored: list[str]
) -> None:
    edited = apply_score_edit(score=corrected_score(), edit=insert_after(previous))

    undone = apply_score_edit(
        score=edited, edit=RestoreReadEvents(element_id=MEASURE_ID, voice_number=1)
    )

    assert ids_of_first_measure(undone) == [f"P1-pg1-m1-v1-{suffix}" for suffix in restored]


def test_an_id_the_correction_removed_cannot_be_reused() -> None:
    edit = replace(insert_after(None), event_id=ElementId("P1-pg1-m1-v1-e3"))

    with pytest.raises(StaleEditError):
        apply_score_edit(score=corrected_score(), edit=edit)


def test_a_full_measure_rest_can_be_inserted() -> None:
    content = RestReading(duration=QUARTER, is_full_measure=True)
    edit = replace(insert_after(None), content=content)

    edited = apply_score_edit(score=two_note_score(), edit=edit)

    inserted = edited.parts[0].measures[0].voices[0].events[0]
    assert isinstance(inserted, Rest)
    assert inserted.is_full_measure
