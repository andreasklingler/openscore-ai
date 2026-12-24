"""Rule checks treat chord notes like single notes."""

from dataclasses import replace

from app.domain.review.model.edits import (
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.review.rule_checks.pitch.extreme_pitch import (
    check_extreme_pitch,
)
from app.domain.review.rule_checks.pitch.tie_target import (
    check_tie_target,
)
from app.domain.review.rule_checks.rhythm.measure_duration import (
    check_measure_duration,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
    NoteReading,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    notes_of_event,
)
from tests.unit.chord_builders import E4, G4, chord, note
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    measure_with_events,
    quarter_note,
    quarter_rest,
    score_of,
)


def test_rest_has_no_notes() -> None:
    assert notes_of_event(quarter_rest("P1-pg1-m1-v1-e1")) == ()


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


def test_a_new_pitch_besides_the_new_duration_stays_a_second_fix() -> None:
    quarter = Duration(note_value=NoteValue.QUARTER)
    half = Duration(note_value=NoteValue.HALF)
    event = chord(event_number=1, pitches=(E4, G4), tied=(False, False))
    f4 = Pitch(step=Step.F, alteration=0, octave=4)
    unsure_notes: list[Note] = []
    for chord_note, new_pitch in zip(event.notes, (E4, f4), strict=True):
        reading = NoteReading(pitch=new_pitch, duration=quarter)
        alternative = AlternativeReading(reading=reading, confidence=0.3)
        provenance = replace(chord_note.provenance, alternative_readings=(alternative,))
        unsure_notes.append(replace(chord_note, duration=half, provenance=provenance))
    others = tuple(quarter_note(f"P1-pg1-m1-v1-e{number}") for number in (2, 3, 4))
    events = (Chord(notes=tuple(unsure_notes)), *others)
    score = score_of(measure_with_events(index=0, events=events))

    issues = check_measure_duration(context_of(score))

    first_two_fixes = issues[0].offered_fixes()[:2]
    assert [fix.edits for fix in first_two_fixes] == [
        (ReplaceEvent(element_id=note.element_id, replacement=alternative.reading),)
        for note in unsure_notes
        for alternative in note.provenance.alternative_readings
    ]
