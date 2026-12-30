"""How the domain handles a chord wherever it handles events."""

from dataclasses import replace

from app.domain.comparison.compared_score import compared_score_from_score
from app.domain.comparison.score_comparison import compare_scores
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.rule_checks.pitch.low_confidence import check_low_confidence
from app.domain.review.rule_checks.pitch.tie_target import check_tie_target
from app.domain.review.rule_checks.rhythm.measure_duration import check_measure_duration
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Chord, Event, Note
from app.domain.score.model.score import Score
from app.domain.score.views.timed_events import timed_events
from app.storage.formats.stored_score import stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    measure_with_events,
    quarter_note,
    score_of,
)

HALF = Duration(note_value=NoteValue.HALF)
E4 = Pitch(step=Step.E, alteration=0, octave=4)
LOWER_ID = ElementId("P1-pg1-m1-v1-e1-n1")
UPPER_ID = ElementId("P1-pg1-m1-v1-e1-n2")


def upper_note() -> Note:
    return replace(quarter_note(UPPER_ID), pitch=E4)


def chord_of(*, lower: Note, upper: Note) -> Chord:
    return Chord(notes=(lower, upper))


def plain_chord() -> Chord:
    return chord_of(lower=quarter_note(LOWER_ID), upper=upper_note())


def score_with_first_event(event: Event) -> Score:
    """One 4/4 measure: the event and three quarter notes."""
    other_notes = tuple(quarter_note(f"P1-pg1-m1-v1-e{number}") for number in (2, 3, 4))
    return score_of(measure_with_events(index=0, events=(event, *other_notes)))


def first_event(score: Score) -> Event:
    return score.parts[0].measures[0].voices[0].events[0]


def test_chord_in_a_score_survives_the_way_through_json() -> None:
    score = score_with_first_event(plain_chord())
    json_text = stored_score_from_score(score).model_dump_json()

    read_back = score_from_stored_score(stored_score_from_json(json_text))

    assert read_back == score


def test_chord_takes_its_duration_once_in_time() -> None:
    score = score_with_first_event(plain_chord())

    voice_line = timed_events(score.parts[0])[0]

    offsets = [timed.position.offset for timed in voice_line.measures[0].events]
    assert offsets == [0, 0.25, 0.5, 0.75]
    assert check_measure_duration(context_of(score)) == ()


def test_unsure_chord_note_gets_its_own_issue() -> None:
    unsure_provenance = replace(upper_note().provenance, confidence=0.1)
    unsure_note = replace(upper_note(), provenance=unsure_provenance)
    score = score_with_first_event(chord_of(lower=quarter_note(LOWER_ID), upper=unsure_note))

    issues = check_low_confidence(context_of(score))

    assert [issue.target_id for issue in issues] == [UPPER_ID]


def test_tie_into_a_chord_without_that_pitch_is_flagged() -> None:
    other_pitch = Pitch(step=Step.G, alteration=0, octave=4)
    tied = replace(quarter_note("P1-pg1-m1-v1-e0"), pitch=other_pitch, tied_to_next=True)
    score = score_of(measure_with_events(index=0, events=(tied, plain_chord())))

    issues = check_tie_target(context_of(score))

    assert "chord without that pitch" in issues[0].message


def test_new_duration_for_one_chord_note_changes_the_whole_chord() -> None:
    edit = ReplaceEvent(element_id=UPPER_ID, replacement=NoteReading(pitch=E4, duration=HALF))

    edited = apply_score_edit(score=score_with_first_event(plain_chord()), edit=edit)

    chord = first_event(edited)
    assert isinstance(chord, Chord)
    assert chord.duration == HALF
    assert [note.element_id for note in chord.notes] == [LOWER_ID, UPPER_ID]


def test_new_pitch_for_one_chord_note_leaves_the_other_note_untouched() -> None:
    f4 = Pitch(step=Step.F, alteration=0, octave=4)
    quarter = Duration(note_value=NoteValue.QUARTER)
    edit = ReplaceEvent(element_id=UPPER_ID, replacement=NoteReading(pitch=f4, duration=quarter))

    edited = apply_score_edit(score=score_with_first_event(plain_chord()), edit=edit)

    chord = first_event(edited)
    assert isinstance(chord, Chord)
    assert chord.notes[0] == quarter_note(LOWER_ID)
    assert (chord.notes[1].element_id, chord.notes[1].pitch) == (UPPER_ID, f4)


def test_chord_is_compared_as_its_set_of_pitches() -> None:
    reordered_chord = Chord(notes=(upper_note(), quarter_note(LOWER_ID)))
    transcribed = compared_score_from_score(score_with_first_event(reordered_chord))
    answer_key = compared_score_from_score(score_with_first_event(plain_chord()))

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 0
    assert comparison.event_counts().pitch_accuracy() == 1
