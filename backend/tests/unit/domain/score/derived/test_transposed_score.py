"""The whole piece moved up or down."""

from dataclasses import replace

from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.derived.transposed_score import key_of_score, transposed_score
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.score import Part, Score
from tests.support.sample_part_scores import PartNotes, score_of_parts


def pitches_of_first_measure(part: Part) -> list[Pitch]:
    events = part.measures[0].voices[0].events
    return [note.pitch for event in events for note in notes_of_event(event)]


def score_in_key(fifths: int) -> Score:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CB",)))
    (part,) = score.parts
    measure = replace(part.measures[0], printed_key_signature=KeySignature(fifths=fifths))
    return replace(score, parts=(replace(part, measures=(measure,)),))


def test_notes_and_key_move_up_a_tone_together() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("CB",)))

    moved = transposed_score(score=score, semitones=2)

    assert key_of_score(moved) == KeySignature(fifths=2)
    assert pitches_of_first_measure(moved.parts[0]) == [
        Pitch(step=Step.D, alteration=0, octave=4),
        Pitch(step=Step.C, alteration=1, octave=5),
    ]


def test_a_move_is_spelled_so_that_the_key_has_the_fewest_signs() -> None:
    score = score_in_key(fifths=0)

    moved = transposed_score(score=score, semitones=1)

    # D flat with five flats, not C sharp with seven sharps.
    assert key_of_score(moved) == KeySignature(fifths=-5)
    assert pitches_of_first_measure(moved.parts[0])[0] == Pitch(
        step=Step.D, alteration=-1, octave=4
    )


def test_no_move_leaves_the_score_as_it_is() -> None:
    score = score_in_key(fifths=3)

    assert transposed_score(score=score, semitones=0) == score
