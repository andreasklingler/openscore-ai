from dataclasses import replace

from app.domain.review.handling.earlier_issues import issues_that_still_hold
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.model.score import Score
from tests.support.sample_scores import score_with_a_tie_into_a_rest


def issue_on(element_id: str) -> ReviewIssue:
    return ReviewIssue(
        issue_id=IssueId(f"tie_target:{element_id}:tie"),
        check_name="tie_target",
        level=IssueLevel.ELEMENT,
        target_id=element_id_from_text(element_id),
        page_number=1,
        position=None,
        message="Doubtful.",
        suggested_action=None,
    )


def without_the_tie(score: Score) -> Score:
    (part,) = score.parts
    (measure,) = part.measures
    (voice,) = measure.voices
    note, rest = voice.events
    untied_voice = replace(voice, events=(replace(note, tied_to_next=False), rest))
    untied_measure = replace(measure, voices=(untied_voice,))
    return replace(score, parts=(replace(part, measures=(untied_measure,)),))


def test_an_issue_in_an_unchanged_bar_is_still_shown() -> None:
    score = score_with_a_tie_into_a_rest()
    issues = (issue_on("P1-pg1-m1-v1-e2"),)

    still_held = issues_that_still_hold(issues=issues, checked_score=score, current_score=score)

    assert still_held == issues


def test_an_issue_in_a_changed_bar_is_hidden() -> None:
    score = score_with_a_tie_into_a_rest()
    issues = (issue_on("P1-pg1-m1-v1-e2"),)

    still_held = issues_that_still_hold(
        issues=issues, checked_score=score, current_score=without_the_tie(score)
    )

    assert still_held == ()
