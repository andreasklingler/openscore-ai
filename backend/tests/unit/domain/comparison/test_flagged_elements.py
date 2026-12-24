from app.domain.comparison.flagged_elements import (
    SourcedIssues,
    flagged_elements,
)
from app.domain.comparison.flags import (
    FlagSource,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
    issue_id_for_score,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.sample_elements import sample_measure

MEASURE_ID = element_id_from_text("P1-m1")
EVENT_ID = element_id_from_text("P1-m1-v1-e1")


def _score() -> Score:
    part = Part(
        element_id=element_id_from_text("P1"),
        name="Melody",
        measures=(sample_measure(element_id=MEASURE_ID, index=0),),
    )
    return Score(title=None, composer=None, parts=(part,))


def _issue(*, level: IssueLevel, target: str) -> ReviewIssue:
    target_id = element_id_from_text(target)
    return ReviewIssue(
        issue_id=issue_id_for_element(check_name="any_check", target_id=target_id, finding_key="x"),
        check_name="any_check",
        level=level,
        target_id=target_id,
        message="Doubtful.",
    )


def test_an_element_issue_flags_its_note_and_names_every_source() -> None:
    issue = _issue(level=IssueLevel.ELEMENT, target=EVENT_ID)

    flagged = flagged_elements(
        score=_score(),
        issues_by_source=(
            SourcedIssues(source=FlagSource.RULE_CHECK, issues=(issue,)),
            SourcedIssues(source=FlagSource.NOTE_HEAD_CHECK, issues=(issue,)),
            SourcedIssues(source=FlagSource.PART_SHEET, issues=(issue,)),
        ),
    )

    assert flagged == {EVENT_ID: frozenset(FlagSource)}


def test_a_measure_issue_flags_every_note_of_the_measure() -> None:
    issue = _issue(level=IssueLevel.MEASURE, target=MEASURE_ID)

    flagged = flagged_elements(
        score=_score(),
        issues_by_source=(SourcedIssues(source=FlagSource.RULE_CHECK, issues=(issue,)),),
    )

    assert flagged == {EVENT_ID: frozenset({FlagSource.RULE_CHECK})}


def test_issues_about_a_part_or_the_score_flag_no_note() -> None:
    part_issue = _issue(level=IssueLevel.PART, target="P1")
    score_issue = ReviewIssue(
        issue_id=issue_id_for_score(check_name="any_check", finding_key="x"),
        check_name="any_check",
        level=IssueLevel.SCORE,
        message="Doubtful.",
    )

    flagged = flagged_elements(
        score=_score(),
        issues_by_source=(
            SourcedIssues(source=FlagSource.RULE_CHECK, issues=(part_issue, score_issue)),
        ),
    )

    assert flagged == {}
