from dataclasses import replace

from app.domain.review.corrections.case_limit import (
    LEFT_AS_READ_PREFIX,
    CaseLimit,
    issues_within_case_limit,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
    issue_id_for_page,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)


def _issue(check_name: str, *, bar: int = 1) -> ReviewIssue:
    target_id = element_id_from_text(f"P1-pg1-m{bar}")
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=check_name, target_id=target_id, finding_key="doubt"
        ),
        check_name=check_name,
        level=IssueLevel.MEASURE,
        target_id=target_id,
        message="Doubtful.",
    )


def _page_issue() -> ReviewIssue:
    return ReviewIssue(
        issue_id=issue_id_for_page(check_name="failed_page", page_number=1, finding_key="failed"),
        check_name="failed_page",
        level=IssueLevel.PAGE,
        page_number=1,
        message="Page 1 could not be read.",
    )


def _cases(issues: tuple[ReviewIssue, ...]) -> list[str]:
    return [issue.check_name for issue in issues if not issue.is_handled_automatically]


_ISSUES = (
    _issue("part_sheet_words"),
    _issue("low_confidence"),
    _issue("part_sheet_note"),
    _issue("measure_duration"),
)


def test_the_most_important_issues_stay_cases_and_the_rest_are_settled() -> None:
    limit = CaseLimit(max_cases=2, decided_count=0)

    limited = issues_within_case_limit(issues=_ISSUES, limit=limit)

    assert [issue.check_name for issue in limited] == [issue.check_name for issue in _ISSUES]
    assert _cases(limited) == ["part_sheet_note", "measure_duration"]
    assert limited[0].is_settled
    assert limited[0].message == f"{LEFT_AS_READ_PREFIX}Doubtful."


def test_what_the_ai_was_unsure_about_is_asked_first() -> None:
    words = _ISSUES[0]
    limit = CaseLimit(max_cases=1, decided_count=0, unsure_issue_ids=frozenset({words.issue_id}))

    limited = issues_within_case_limit(issues=_ISSUES, limit=limit)

    assert _cases(limited) == ["part_sheet_words"]


def test_each_decision_uses_up_a_case() -> None:
    limit = CaseLimit(max_cases=5, decided_count=4)

    limited = issues_within_case_limit(issues=_ISSUES, limit=limit)

    assert _cases(limited) == ["measure_duration"]


def test_a_page_problem_is_always_a_case() -> None:
    limit = CaseLimit(max_cases=0, decided_count=3)

    limited = issues_within_case_limit(issues=(_page_issue(), *_ISSUES), limit=limit)

    assert _cases(limited) == ["failed_page"]


def test_handled_issues_take_no_case_and_stay_as_they_are() -> None:
    handled = replace(_issue("tie_target", bar=2), is_settled=True)
    limit = CaseLimit(max_cases=4, decided_count=0)

    limited = issues_within_case_limit(issues=(handled, *_ISSUES), limit=limit)

    assert limited == (handled, *_ISSUES)
