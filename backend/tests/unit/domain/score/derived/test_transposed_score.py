"""The whole piece moved up or down."""

from dataclasses import replace

import pytest

from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.derived.transposed_score import key_of_score, transposed_score
from app.domain.score.model.events import Note, notes_of_event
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


def test_a_key_that_would_need_too_many_signs_is_respelled_together_with_its_notes() -> None:
    score = score_in_key(fifths=4)

    moved = transposed_score(score=score, semitones=-1)

    # E major down a semitone is E flat major, not D sharp major, and its C becomes C flat.
    assert key_of_score(moved) == KeySignature(fifths=-3)
    assert pitches_of_first_measure(moved.parts[0])[0] == Pitch(
        step=Step.C, alteration=-1, octave=4
    )


@pytest.mark.parametrize("fifths", range(-7, 8))
def test_every_key_can_be_moved_by_every_distance(fifths: int) -> None:
    for semitones in (-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6):
        moved = transposed_score(score=score_in_key(fifths=fifths), semitones=semitones)

        assert abs(key_of_score(moved).fifths) <= 6


def test_a_tie_into_a_new_key_keeps_its_spelling() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("F", "F")))
    (part,) = score.parts
    first, second = part.measures
    note = first.voices[0].events[0]
    assert isinstance(note, Note)
    tied_voice = replace(first.voices[0], events=(replace(note, tied_to_next=True),))
    first = replace(first, voices=(tied_voice,))
    second = replace(second, printed_key_signature=KeySignature(fifths=5))
    score = replace(score, parts=(replace(part, measures=(first, second)),))

    moved = transposed_score(score=score, semitones=2)

    # The second key is written as D flat, but the note tied into it stays a G, not A double flat.
    first_bar, second_bar = moved.parts[0].measures
    assert [note.pitch for note in notes_of_event(first_bar.voices[0].events[0])] == [
        note.pitch for note in notes_of_event(second_bar.voices[0].events[0])
    ]
