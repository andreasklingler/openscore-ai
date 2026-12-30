from dataclasses import replace

import pytest

from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits.sign_edit_types import SetArticulations
from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.articulation import Articulation
from app.domain.score.model.events import articulations_of_event
from app.domain.score.model.measure import Voice
from app.domain.score.model.note_texts import note_texts
from app.domain.score.model.score import Score
from tests.support.sample_scores import score_with_a_tie_into_a_rest, two_note_chord

REST_ID = ElementId("P1-pg1-m1-v1-e2")


def _score_with_a_staccato_chord() -> Score:
    score = score_with_a_tie_into_a_rest()
    lower_note, upper_note = two_note_chord().notes
    staccato = (Articulation.STACCATO,)
    chord = replace(
        two_note_chord(),
        notes=(
            replace(lower_note, articulations=staccato),
            replace(upper_note, articulations=staccato),
        ),
    )
    part = score.parts[0]
    measure = replace(part.measures[0], voices=(Voice(voice_number=1, events=(chord,)),))
    measures = (measure, *part.measures[1:])
    return replace(score, parts=(replace(part, measures=measures), *score.parts[1:]))


def test_a_mark_taken_off_one_note_leaves_the_whole_chord() -> None:
    lower_note_id = two_note_chord().notes[0].element_id
    edit = SetArticulations(element_id=lower_note_id, articulations=())

    changed = apply_score_edit(score=_score_with_a_staccato_chord(), edit=edit)

    chord = changed.parts[0].measures[0].voices[0].events[0]
    assert articulations_of_event(chord) == ()


def test_a_staccato_for_what_is_now_a_rest_is_stale() -> None:
    edit = SetArticulations(element_id=REST_ID, articulations=(Articulation.STACCATO,))

    with pytest.raises(StaleEditError):
        apply_score_edit(score=score_with_a_tie_into_a_rest(), edit=edit)


def test_a_note_without_marks_reads_as_in_stored_proposal_fingerprints() -> None:
    voice = score_with_a_tie_into_a_rest().parts[0].measures[0].voices[0]

    said = repr(note_texts(voice))

    assert "syllable='')" in said
    assert "articulations" not in said
