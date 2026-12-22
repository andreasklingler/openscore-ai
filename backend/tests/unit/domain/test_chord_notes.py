"""Chord notes are handled like single notes: ties, sound, range and note heads."""

from dataclasses import replace
from fractions import Fraction

from app.domain.review.edits import RemoveTie, ReplaceEvent
from app.domain.review.issues import SuggestedFix
from app.domain.review.rule_checks.extreme_pitch import check_extreme_pitch
from app.domain.review.rule_checks.measure_duration import check_measure_duration
from app.domain.review.rule_checks.tie_target import check_tie_target
from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Note, notes_of_event
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import AlternativeReading, NoteReading
from app.exporters.music21_export import musicxml_from_score
from app.exporters.sounding_notes import sounding_voice_lines
from app.exporters.tie_marks import TieMark, tie_marks_of_part
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    measure_with_events,
    quarter_note,
    quarter_rest,
    score_of,
)

E4 = Pitch(step=Step.E, alteration=0, octave=4)
G4 = Pitch(step=Step.G, alteration=0, octave=4)


def note(*, element_id: str, pitch: Pitch, tied_to_next: bool = False) -> Note:
    return replace(quarter_note(element_id), pitch=pitch, tied_to_next=tied_to_next)


def chord(*, event_number: int, pitches: tuple[Pitch, Pitch], tied: tuple[bool, bool]) -> Chord:
    first_id = f"P1-pg1-m1-v1-e{event_number}-n1"
    second_id = f"P1-pg1-m1-v1-e{event_number}-n2"
    return Chord(
        notes=(
            note(element_id=first_id, pitch=pitches[0], tied_to_next=tied[0]),
            note(element_id=second_id, pitch=pitches[1], tied_to_next=tied[1]),
        )
    )


def test_rest_has_no_notes() -> None:
    assert notes_of_event(quarter_rest("P1-pg1-m1-v1-e1")) == ()


def test_tied_chord_note_is_marked_and_sounds_on() -> None:
    first = chord(event_number=1, pitches=(E4, G4), tied=(True, False))
    second = chord(event_number=2, pitches=(E4, G4), tied=(False, False))
    score = score_of(measure_with_events(index=0, events=(first, second)))

    tie_marks = tie_marks_of_part(score.parts[0])
    sounding_notes = sounding_voice_lines(score.parts[0])[0].notes

    assert tie_marks == {
        ElementId("P1-pg1-m1-v1-e1-n1"): TieMark.START,
        ElementId("P1-pg1-m1-v1-e2-n1"): TieMark.STOP,
    }
    assert [(sounding.pitch, sounding.length) for sounding in sounding_notes] == [
        (E4, Fraction(1, 2)),
        (G4, Fraction(1, 4)),
        (G4, Fraction(1, 4)),
    ]
    assert musicxml_from_score(score).count(b'<tie type="') == 2


def test_broken_tie_from_a_chord_note_is_flagged() -> None:
    first = chord(event_number=1, pitches=(E4, G4), tied=(False, True))
    second = note(element_id="P1-pg1-m1-v1-e2", pitch=E4)
    score = score_of(measure_with_events(index=0, events=(first, second)))

    issues = check_tie_target(context_of(score))

    fix = issues[0].suggested_action
    assert isinstance(fix, SuggestedFix)
    assert fix.edits == (RemoveTie(element_id=ElementId("P1-pg1-m1-v1-e1-n2")),)


def test_chord_note_far_off_the_staff_is_flagged_alone() -> None:
    very_high = Pitch(step=Step.C, alteration=0, octave=8)
    event = chord(event_number=1, pitches=(E4, very_high), tied=(False, False))
    score = score_of(measure_with_events(index=0, events=(event,)))

    issues = check_extreme_pitch(context_of(score))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1-v1-e1-n2"]


def test_same_new_duration_on_both_chord_notes_is_one_fix() -> None:
    quarter = Duration(note_value=NoteValue.QUARTER)
    half = Duration(note_value=NoteValue.HALF)
    event = chord(event_number=1, pitches=(E4, G4), tied=(False, False))
    unsure_notes: list[Note] = []
    for chord_note in event.notes:
        reading = NoteReading(pitch=chord_note.pitch, duration=quarter)
        alternative = AlternativeReading(reading=reading, confidence=0.3)
        provenance = replace(chord_note.provenance, alternative_readings=(alternative,))
        unsure_notes.append(replace(chord_note, duration=half, provenance=provenance))
    others = tuple(quarter_note(f"P1-pg1-m1-v1-e{number}") for number in (2, 3, 4))
    events = (Chord(notes=tuple(unsure_notes)), *others)
    score = score_of(measure_with_events(index=0, events=events))

    issues = check_measure_duration(context_of(score))

    fix = issues[0].suggested_action
    assert isinstance(fix, SuggestedFix)
    assert [edit for edit in fix.edits if isinstance(edit, ReplaceEvent)] == [
        ReplaceEvent(
            element_id=ElementId("P1-pg1-m1-v1-e1-n1"),
            replacement=NoteReading(pitch=E4, duration=quarter),
        )
    ]
