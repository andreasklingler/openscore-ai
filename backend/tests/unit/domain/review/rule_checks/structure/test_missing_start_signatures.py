from dataclasses import replace

from app.domain.review.model.issues import (
    IssueLevel,
)
from app.domain.review.rule_checks.structure.missing_start_signatures import (
    check_missing_start_signatures,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.measure import (
    Voice,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    quarter_note,
    score_of,
)


def test_first_measure_with_time_signature_and_clef_has_no_issues() -> None:
    context = context_of(score_of(full_measure(0), full_measure(1)))

    issues = check_missing_start_signatures(context)

    assert issues == ()


def test_missing_time_signature_is_reported_once_on_the_first_measure() -> None:
    first_measure = replace(full_measure(0), printed_time_signature=None)
    context = context_of(score_of(first_measure, full_measure(1)))

    issues = check_missing_start_signatures(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "missing_start_signatures:P1-pg1-m1:time"
    assert only_issue.level == IssueLevel.MEASURE
    assert only_issue.target_id == ElementId("P1-pg1-m1")
    assert only_issue.suggested_action is None


def test_missing_clef_is_reported_on_the_first_measure() -> None:
    first_measure = replace(full_measure(0), printed_clefs=())
    context = context_of(score_of(first_measure))

    issues = check_missing_start_signatures(context)

    assert [issue.issue_id for issue in issues] == ["missing_start_signatures:P1-pg1-m1:clef"]


def test_a_second_staff_without_clef_counts_as_missing_clef() -> None:
    first_measure = full_measure(0)
    voice_on_staff_2 = Voice(
        voice_number=2, staff_number=2, events=(quarter_note("P1-pg1-m1-v2-e1"),)
    )
    two_staff_measure = replace(first_measure, voices=(*first_measure.voices, voice_on_staff_2))
    context = context_of(score_of(two_staff_measure))

    issues = check_missing_start_signatures(context)

    assert [issue.issue_id for issue in issues] == ["missing_start_signatures:P1-pg1-m1:clef"]
