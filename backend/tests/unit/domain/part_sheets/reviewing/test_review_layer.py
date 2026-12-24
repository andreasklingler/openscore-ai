import asyncio

import pytest

from app.domain.part_sheets.reviewing.issue_builder import ConfirmedPartSheet
from app.domain.part_sheets.reviewing.review_layer import (
    PartSheetComparisonLayer,
    differences_to_judge,
)
from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.model.issue_id import IssueId
from app.domain.review.model.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import BoundingBox
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import PartNotes, score_of_parts

NOTE_BOX = BoundingBox(x0=0.1, y0=0.1, x1=0.2, y1=0.2)


def one_part(*measures: str) -> Score:
    return score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=measures))


def issues_of(*, score: Score, sheet: Score) -> tuple[ReviewIssue, ...]:
    confirmed = ConfirmedPartSheet(
        source_number=2, name="soprano.pdf", part_id=ElementId("P1"), sheet_score=sheet
    )
    layer = PartSheetComparisonLayer(sheets=(confirmed,))
    return asyncio.run(layer.run(score))


def fix_of(issue: ReviewIssue) -> SuggestedFix:
    assert isinstance(issue.suggested_action, SuggestedFix)
    return issue.suggested_action


def assert_accepting_resolves(*, score: Score, sheet: Score) -> None:
    (issue,) = issues_of(score=score, sheet=sheet)

    fixed = apply_suggested_fix(score=score, fix=fix_of(issue))

    assert issues_of(score=fixed, sheet=sheet) == ()


def test_a_differing_note_offers_the_sheets_reading() -> None:
    (issue,) = issues_of(score=one_part("CDEF"), sheet=one_part("CDGF"))

    assert issue.target_id == "P1-pg1-m1-v1-e3"
    assert issue.message == "Part sheet 'soprano.pdf' has G4 quarter here."
    assert fix_of(issue).description == "Change to G4 quarter"
    assert_accepting_resolves(score=one_part("CDEF"), sheet=one_part("CDGF"))


def test_notes_missed_in_a_row_are_added_in_their_order() -> None:
    (issue,) = issues_of(score=one_part("CF"), sheet=one_part("CDEF"))

    assert fix_of(issue).description == "Add D4 quarter, E4 quarter"
    assert_accepting_resolves(score=one_part("CF"), sheet=one_part("CDEF"))


def test_a_note_too_many_can_be_removed() -> None:
    (issue,) = issues_of(score=one_part("CDEF"), sheet=one_part("CDF"))

    assert fix_of(issue).description == "Remove the E4 quarter"
    assert_accepting_resolves(score=one_part("CDEF"), sheet=one_part("CDF"))


def test_a_missing_bar_has_no_fix() -> None:
    (issue,) = issues_of(score=one_part("CDEF", "EEFF"), sheet=one_part("CDEF", "GABC", "EEFF"))

    assert issue.level is IssueLevel.MEASURE
    assert issue.suggested_action is None


def test_issue_ids_stay_the_same_between_runs() -> None:
    first = issues_of(score=one_part("CDEF"), sheet=one_part("CDGF"))
    again = issues_of(score=one_part("CDEF"), sheet=one_part("CDAF"))

    assert [issue.issue_id for issue in first] == [issue.issue_id for issue in again]


@pytest.mark.parametrize(
    ("score_measure", "sheet_measure"),
    [("CDEFG", "CDEFGA"), ("CDEF", "CDEFG")],
)
def test_no_fix_is_offered_that_would_overfill_the_bar(
    score_measure: str, sheet_measure: str
) -> None:
    (issue,) = issues_of(score=one_part(score_measure), sheet=one_part(sheet_measure))

    assert issue.suggested_action is None


def test_a_line_that_differs_all_through_is_one_issue() -> None:
    score = one_part("CDEF", "GABC")
    sheet = one_part("AAAA", "GABC")

    (issue,) = issues_of(score=score, sheet=sheet)

    assert issue.issue_id == "part_sheet_note:P1-pg1-m1:s2-line4"
    assert "differs from the score in 4 places on this line (bars 1 to 2)" in issue.message
    assert fix_of(issue).description == "Take the sheet's reading in 4 places"
    assert issues_of(score=apply_suggested_fix(score=score, fix=fix_of(issue)), sheet=sheet) == ()


def judged(*, score: Score, sheet: Score, decided: tuple[str, ...] = ()) -> list[str | None]:
    confirmed = ConfirmedPartSheet(
        source_number=2, name="soprano.pdf", part_id=ElementId("P1"), sheet_score=sheet
    )
    issues = differences_to_judge(
        score=score,
        sheet=confirmed,
        decided_issue_ids=frozenset(IssueId(issue_id) for issue_id in decided),
    )
    return [issue.target_id for issue in issues]


def test_a_line_the_user_decided_on_is_not_given_to_the_ai() -> None:
    score = one_part("CDEF", "GABC")
    sheet = one_part("AAAA", "GABC")

    decided = ("part_sheet_note:P1-pg1-m1:s2-line4",)

    assert judged(score=score, sheet=sheet, decided=decided) == []
