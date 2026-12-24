"""How the domain handles a chord wherever it handles events."""

from dataclasses import replace

import pytest

from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    compare_scores,
    compared_score_from_score,
)
from app.domain.review.handling.apply_fix import (
    StaleEditError,
    apply_score_edit,
)
from app.domain.review.model.edits import (
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.review.rule_checks.pitch.low_confidence import (
    check_low_confidence,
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
    RestReading,
)
from app.domain.score.model.element_provenance import (
    provenance_of_element,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.score.views.timed_events import (
    timed_events,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.storage.formats.stored_score import (
    stored_score_from_json,
)
from app.storage.formats.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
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


def test_chord_note_ids_must_be_unique_in_the_score() -> None:
    repeated_note = quarter_note("P1-pg1-m1-v1-e2")
    chord = chord_of(lower=repeated_note, upper=upper_note())

    with pytest.raises(InvalidDomainValueError, match="element ids"):
        score_with_first_event(chord)


def test_provenance_of_a_chord_note_is_found_by_its_id() -> None:
    score = score_with_first_event(plain_chord())

    provenance = provenance_of_element(score=score, element_id=UPPER_ID)

    assert provenance == upper_note().provenance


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


def test_alternative_duration_of_a_chord_note_can_fix_the_measure() -> None:
    alternative = AlternativeReading(
        reading=NoteReading(pitch=E4, duration=Duration(note_value=NoteValue.QUARTER)),
        confidence=0.3,
    )
    provenance = replace(upper_note().provenance, alternative_readings=(alternative,))
    half_lower = replace(quarter_note(LOWER_ID), duration=HALF)
    half_upper = replace(upper_note(), duration=HALF, provenance=provenance)
    score = score_with_first_event(chord_of(lower=half_lower, upper=half_upper))

    issues = check_measure_duration(context_of(score))

    suggested_action = issues[0].suggested_action
    assert isinstance(suggested_action, SuggestedFix)
    assert suggested_action.edits == (
        ReplaceEvent(element_id=UPPER_ID, replacement=alternative.reading),
    )


def test_tie_into_a_chord_with_that_pitch_is_fine() -> None:
    tied = replace(quarter_note("P1-pg1-m1-v1-e0"), pitch=E4, tied_to_next=True)
    score = score_of(measure_with_events(index=0, events=(tied, plain_chord())))

    assert check_tie_target(context_of(score)) == ()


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


def test_rest_for_a_chord_note_is_rejected() -> None:
    edit = ReplaceEvent(element_id=UPPER_ID, replacement=RestReading(duration=HALF))

    with pytest.raises(StaleEditError, match="one note of a chord"):
        apply_score_edit(score=score_with_first_event(plain_chord()), edit=edit)


def test_new_pitch_for_one_chord_note_leaves_the_other_note_untouched() -> None:
    f4 = Pitch(step=Step.F, alteration=0, octave=4)
    quarter = Duration(note_value=NoteValue.QUARTER)
    edit = ReplaceEvent(element_id=UPPER_ID, replacement=NoteReading(pitch=f4, duration=quarter))

    edited = apply_score_edit(score=score_with_first_event(plain_chord()), edit=edit)

    chord = first_event(edited)
    assert isinstance(chord, Chord)
    assert chord.notes[0] == quarter_note(LOWER_ID)
    assert (chord.notes[1].element_id, chord.notes[1].pitch) == (UPPER_ID, f4)


def test_unsure_chord_note_is_offered_no_rest_but_the_next_best_reading() -> None:
    quarter = Duration(note_value=NoteValue.QUARTER)
    rest_alternative = AlternativeReading(reading=RestReading(duration=quarter), confidence=0.6)
    note_reading = NoteReading(pitch=E4, duration=quarter)
    note_alternative = AlternativeReading(reading=note_reading, confidence=0.2)
    provenance = replace(
        upper_note().provenance,
        confidence=0.1,
        alternative_readings=(rest_alternative, note_alternative),
    )
    unsure_note = replace(upper_note(), provenance=provenance)
    score = score_with_first_event(chord_of(lower=quarter_note(LOWER_ID), upper=unsure_note))

    issues = check_low_confidence(context_of(score))

    fix = issues[0].suggested_action
    assert isinstance(fix, SuggestedFix)
    assert fix.edits == (ReplaceEvent(element_id=UPPER_ID, replacement=note_reading),)


def test_tie_is_removed_from_one_chord_note_only() -> None:
    tied_lower = replace(quarter_note(LOWER_ID), tied_to_next=True)
    tied_upper = replace(upper_note(), tied_to_next=True)
    score = score_with_first_event(chord_of(lower=tied_lower, upper=tied_upper))

    edited = apply_score_edit(score=score, edit=RemoveTie(element_id=UPPER_ID))

    chord = first_event(edited)
    assert isinstance(chord, Chord)
    assert [note.tied_to_next for note in chord.notes] == [True, False]


def test_edit_of_a_missing_chord_note_is_stale() -> None:
    score = score_with_first_event(plain_chord())

    with pytest.raises(StaleEditError):
        apply_score_edit(score=score, edit=RemoveTie(element_id=ElementId("P1-pg1-m1-v1-e9")))


def test_chord_is_compared_as_its_set_of_pitches() -> None:
    reordered_chord = Chord(notes=(upper_note(), quarter_note(LOWER_ID)))
    transcribed = compared_score_from_score(score_with_first_event(reordered_chord))
    answer_key = compared_score_from_score(score_with_first_event(plain_chord()))

    comparison = compare_scores(transcribed=transcribed, answer_key=answer_key)

    assert comparison.event_counts().edit_distance == 0
    assert comparison.event_counts().pitch_accuracy() == 1


def test_wrong_pitch_in_a_chord_counts_against_the_pitch_accuracy() -> None:
    wrong_upper = replace(upper_note(), pitch=Pitch(step=Step.G, alteration=0, octave=4))
    wrong_chord = chord_of(lower=quarter_note(LOWER_ID), upper=wrong_upper)
    transcribed = compared_score_from_score(score_with_first_event(wrong_chord))
    answer_key = compared_score_from_score(score_with_first_event(plain_chord()))

    counts = compare_scores(transcribed=transcribed, answer_key=answer_key).event_counts()

    assert counts.edit_distance == 1
    assert counts.equal_pitch_count == 3


def test_compared_chord_needs_pitches() -> None:
    with pytest.raises(InvalidDomainValueError, match="chord pitches"):
        ComparedEvent(kind=ComparedEventKind.CHORD, pitch=None, length=HALF.length())


def test_measure_fix_never_offers_a_rest_for_a_chord_note() -> None:
    quarter = Duration(note_value=NoteValue.QUARTER)
    rest_alternative = AlternativeReading(reading=RestReading(duration=quarter), confidence=0.3)
    provenance = replace(upper_note().provenance, alternative_readings=(rest_alternative,))
    half_lower = replace(quarter_note(LOWER_ID), duration=HALF)
    half_upper = replace(upper_note(), duration=HALF, provenance=provenance)
    score = score_with_first_event(chord_of(lower=half_lower, upper=half_upper))

    issues = check_measure_duration(context_of(score))

    replacements = [
        edit.replacement
        for fix in issues[0].offered_fixes()
        for edit in fix.edits
        if isinstance(edit, ReplaceEvent)
    ]
    assert len(replacements) > 0
    assert not any(isinstance(replacement, RestReading) for replacement in replacements)
