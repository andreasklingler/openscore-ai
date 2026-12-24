from dataclasses import replace
from fractions import Fraction

from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.review.model.issues import (
    IssueLevel,
    SuggestedFix,
)
from app.domain.review.rule_checks.pitch.low_confidence import (
    check_low_confidence,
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
from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    measure_with_events,
    quarter_note,
    score_of,
)

UNSURE_NOTE_ID = ElementId("P1-pg1-m1-v1-e2")
D_4 = Pitch(step=Step.D, alteration=0, octave=4)
QUARTER = Duration(note_value=NoteValue.QUARTER)
LIKELY_READING = AlternativeReading(
    reading=NoteReading(pitch=D_4, duration=QUARTER), confidence=0.35
)
UNLIKELY_READING = AlternativeReading(reading=RestReading(duration=QUARTER), confidence=0.1)


def _note_with_confidence(
    *, confidence: float, alternatives: tuple[AlternativeReading, ...]
) -> Note:
    note = quarter_note(UNSURE_NOTE_ID)
    provenance = replace(note.provenance, confidence=confidence, alternative_readings=alternatives)
    return replace(note, provenance=provenance)


def _score_with_second_note(second_note: Note) -> Score:
    events = (
        quarter_note("P1-pg1-m1-v1-e1"),
        second_note,
        quarter_note("P1-pg1-m1-v1-e3"),
        quarter_note("P1-pg1-m1-v1-e4"),
    )
    return score_of(measure_with_events(index=0, events=events))


def test_confident_score_has_no_issues() -> None:
    context = context_of(score_of(full_measure(0), full_measure(1)))

    issues = check_low_confidence(context)

    assert issues == ()


def test_unsure_note_is_reported_with_its_most_likely_alternative_as_fix() -> None:
    unsure_note = _note_with_confidence(
        confidence=0.4, alternatives=(UNLIKELY_READING, LIKELY_READING)
    )
    context = context_of(_score_with_second_note(unsure_note))

    issues = check_low_confidence(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "low_confidence:P1-pg1-m1-v1-e2:confidence"
    assert only_issue.level == IssueLevel.ELEMENT
    assert only_issue.target_id == UNSURE_NOTE_ID
    assert only_issue.page_number == 1
    assert only_issue.position == ScorePosition(measure_index=0, offset=Fraction(1, 4))
    assert only_issue.suggested_action == SuggestedFix(
        description="Change to D4 quarter",
        edits=(ReplaceEvent(element_id=UNSURE_NOTE_ID, replacement=LIKELY_READING.reading),),
    )


def test_unsure_note_without_alternatives_offers_no_fix() -> None:
    unsure_note = _note_with_confidence(confidence=0.4, alternatives=())
    context = context_of(_score_with_second_note(unsure_note))

    issues = check_low_confidence(context)

    assert issues[0].suggested_action is None


def test_note_exactly_at_the_threshold_is_not_reported() -> None:
    note_at_threshold = _note_with_confidence(confidence=0.6, alternatives=())
    context = context_of(_score_with_second_note(note_at_threshold))

    issues = check_low_confidence(context)

    assert issues == ()


def test_unsure_measure_is_reported_without_fix() -> None:
    confident_measure = full_measure(1)
    unsure_provenance = replace(confident_measure.provenance, confidence=0.3)
    unsure_measure: Measure = replace(confident_measure, provenance=unsure_provenance)
    context = context_of(score_of(full_measure(0), unsure_measure))

    issues = check_low_confidence(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "low_confidence:P1-pg1-m2:confidence"
    assert only_issue.level == IssueLevel.MEASURE
    assert only_issue.position == ScorePosition(measure_index=1, offset=Fraction(0))
    assert only_issue.suggested_action is None
