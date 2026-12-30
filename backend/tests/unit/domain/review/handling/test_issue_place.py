from dataclasses import replace

from app.domain.review.handling.issue_place import part_and_voice_of_issue
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from tests.unit.domain.review.rule_checks.score_builders import full_measure, quarter_note, score_of

SECOND_VOICE_NOTE_ID = ElementId("P1-pg1-m1-v3-e1")


def _issue(*, target_id: str, finding_key: str = "confidence") -> ReviewIssue:
    check_name = "low_confidence" if finding_key == "confidence" else "measure_duration"
    issue_id = issue_id_for_element(
        check_name=check_name, target_id=ElementId(target_id), finding_key=finding_key
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=check_name,
        level=IssueLevel.ELEMENT,
        target_id=ElementId(target_id),
        message="Hard to read.",
    )


def _measure_with_two_voices(*, staff_number: int) -> Measure:
    measure = full_measure(0)
    note = quarter_note(SECOND_VOICE_NOTE_ID)
    second = Voice(voice_number=3, staff_number=staff_number, events=(note,))
    return replace(measure, voices=(*measure.voices, second))


def _score_with_part(*, name: str, measure: Measure) -> Score:
    part = Part(element_id=ElementId("P1"), name=name, measures=(measure,))
    return Score(parts=(part,))


def test_a_single_line_score_names_no_part() -> None:
    issue = _issue(target_id="P1-pg1-m1-v1-e1")

    assert part_and_voice_of_issue(issue=issue, score=score_of(full_measure(0))) is None


def test_a_note_of_a_joint_part_names_its_voice() -> None:
    score = _score_with_part(name="S/A", measure=_measure_with_two_voices(staff_number=1))

    label = part_and_voice_of_issue(issue=_issue(target_id=SECOND_VOICE_NOTE_ID), score=score)

    assert label == "S/A voice 3"


def test_a_note_of_a_keyboard_part_names_its_staff_and_voice() -> None:
    score = _score_with_part(name="Organ", measure=_measure_with_two_voices(staff_number=2))

    label = part_and_voice_of_issue(issue=_issue(target_id=SECOND_VOICE_NOTE_ID), score=score)

    assert label == "Organ staff 2, voice 3"
