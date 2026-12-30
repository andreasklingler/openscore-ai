from dataclasses import replace

from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.review_issue import IssueLevel, SuggestedFix
from app.domain.review.rule_checks.rhythm.measure_duration import check_measure_duration
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import AlternativeReading, NoteReading
from app.domain.score.model.events import Event, Note, Rest
from app.domain.score.model.measure import Voice
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    measure_with_events,
    quarter_note,
    quarter_rest,
    score_of,
)

HALF = Duration(note_value=NoteValue.HALF)
WHOLE = Duration(note_value=NoteValue.WHOLE)
QUARTER = Duration(note_value=NoteValue.QUARTER)
D_4 = Pitch(step=Step.D, alteration=0, octave=4)
SHORT_NOTE_ID = ElementId("P1-pg1-m1-v1-e3")


def _three_quarters_and(last_event: Event) -> tuple[Event, ...]:
    return (
        quarter_note("P1-pg1-m1-v1-e1"),
        quarter_note("P1-pg1-m1-v1-e2"),
        last_event,
    )


def _note_with_alternatives(*alternatives: AlternativeReading) -> Note:
    note = quarter_note(SHORT_NOTE_ID)
    provenance = replace(note.provenance, alternative_readings=alternatives)
    return replace(note, provenance=provenance)


def _full_measure_rest(element_id: str) -> Rest:
    return replace(quarter_rest(element_id), duration=WHOLE, is_full_measure=True)


def test_measures_that_fill_the_time_signature_have_no_issues() -> None:
    context = context_of(score_of(full_measure(0), full_measure(1)))

    issues = check_measure_duration(context)

    assert issues == ()


def test_short_voice_is_reported_with_its_beat_count() -> None:
    events = _three_quarters_and(quarter_note(SHORT_NOTE_ID))
    context = context_of(score_of(measure_with_events(index=0, events=events)))

    issues = check_measure_duration(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "measure_duration:P1-pg1-m1:1"
    assert only_issue.level == IssueLevel.MEASURE
    assert only_issue.target_id == ElementId("P1-pg1-m1")
    assert only_issue.message == (
        "The notes and rests of voice 1 add up to 3 beats, but the 4/4 time signature needs 4."
    )
    assert only_issue.suggested_action is None


def test_the_one_alternative_that_makes_the_voice_fit_is_offered_as_fix() -> None:
    fitting_reading = NoteReading(pitch=D_4, duration=HALF)
    still_short_reading = NoteReading(pitch=D_4, duration=QUARTER)
    events = _three_quarters_and(
        _note_with_alternatives(
            AlternativeReading(reading=still_short_reading, confidence=0.3),
            AlternativeReading(reading=fitting_reading, confidence=0.2),
        )
    )
    context = context_of(score_of(measure_with_events(index=0, events=events)))

    issues = check_measure_duration(context)

    assert issues[0].suggested_action == SuggestedFix(
        description="Change to D4 half",
        edits=(ReplaceEvent(element_id=SHORT_NOTE_ID, replacement=fitting_reading),),
    )


def test_full_measure_rest_alone_fits_the_measure() -> None:
    events = (_full_measure_rest("P1-pg1-m1-v1-e1"),)
    context = context_of(score_of(measure_with_events(index=0, events=events)))

    issues = check_measure_duration(context)

    assert issues == ()


def test_each_voice_is_checked_on_its_own() -> None:
    fitting_measure = full_measure(0)
    short_second_voice = Voice(voice_number=2, events=(quarter_note("P1-pg1-m1-v2-e1"),))
    two_voice_measure = replace(
        fitting_measure, voices=(*fitting_measure.voices, short_second_voice)
    )
    context = context_of(score_of(two_voice_measure))

    issues = check_measure_duration(context)

    assert [issue.issue_id for issue in issues] == ["measure_duration:P1-pg1-m1:2"]
