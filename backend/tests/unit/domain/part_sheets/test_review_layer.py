import asyncio
from dataclasses import replace

import pytest

from app.domain.part_sheets.review_layer import (
    ConfirmedPartSheet,
    PartSheetComparisonLayer,
    differences_to_judge,
)
from app.domain.review.handling.apply_fix import (
    apply_suggested_fix,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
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
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts

NOTE_BOX = BoundingBox(x0=0.1, y0=0.1, x1=0.2, y1=0.2)
BAR_BOX = BoundingBox(x0=0.1, y0=0.1, x1=0.9, y1=0.2)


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


def test_a_missed_first_note_is_an_issue_of_the_bar() -> None:
    (issue,) = issues_of(score=one_part("DEF"), sheet=one_part("CDEF"))

    assert issue.level is IssueLevel.MEASURE
    assert issue.target_id == "P1-pg1-m1"
    assert_accepting_resolves(score=one_part("DEF"), sheet=one_part("CDEF"))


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


def test_bars_before_the_first_and_after_it_are_two_issues() -> None:
    issues = issues_of(
        score=one_part("CDEF", "EEFF"), sheet=one_part("GGGG", "CDEF", "AAAA", "EEFF")
    )

    assert len({issue.issue_id for issue in issues}) == 2
    assert sorted(issue.message.split(" bars ")[1] for issue in issues) == [
        "after this one.",
        "before this one.",
    ]


@pytest.mark.parametrize(
    ("score_measure", "sheet_measure"),
    [("CF", "CDEF"), ("CDEF", "CDF"), ("CDEF", "CDGF"), ("DEF", "CDEF")],
)
def test_a_score_with_an_accepted_fix_can_be_exported(
    score_measure: str, sheet_measure: str
) -> None:
    score = one_part(score_measure)
    (issue,) = issues_of(score=score, sheet=one_part(sheet_measure))

    fixed = apply_suggested_fix(score=score, fix=fix_of(issue))

    assert musicxml_from_score(fixed)


def with_boxes_by_kind(score: Score) -> Score:
    """Give notes and bars boxes that tell them apart."""
    part = score.parts[0]
    measures = tuple(_with_boxes(measure) for measure in part.measures)
    return replace(score, parts=(replace(part, measures=measures),))


def _with_boxes(measure: Measure) -> Measure:
    notes = tuple(
        replace(event, provenance=replace(event.provenance, bounding_box=NOTE_BOX))
        for event in measure.voices[0].events
        if isinstance(event, Note)
    )
    return replace(
        measure,
        provenance=replace(measure.provenance, bounding_box=BAR_BOX),
        voices=(replace(measure.voices[0], events=notes),),
    )


def place_kind(issue: ReviewIssue) -> str:
    place = issue.part_sheet_place
    if place is None:
        return "nowhere"
    assert (place.source_number, place.file_name, place.page_number) == (2, "soprano.pdf", 1)
    return "note" if place.bounding_box == NOTE_BOX else "bar"


@pytest.mark.parametrize(
    ("score_measures", "sheet_measures", "expected_places"),
    [
        (("CDEF",), ("CDGF",), ["note"]),
        (("CF",), ("CDEF",), ["note"]),
        (("CDEF",), ("CDF",), ["bar"]),
        (("CDEF", "EEFF"), ("CDEF", "GABC", "EEFF"), ["bar"]),
        (("CDEF", "GABC", "EEFF"), ("CDEF", "EEFF"), ["nowhere"]),
    ],
)
def test_an_issue_names_the_place_of_the_passage_on_the_sheet(
    score_measures: tuple[str, ...],
    sheet_measures: tuple[str, ...],
    expected_places: list[str],
) -> None:
    sheet = with_boxes_by_kind(one_part(*sheet_measures))

    issues = issues_of(score=one_part(*score_measures), sheet=sheet)

    assert [place_kind(issue) for issue in issues] == expected_places


def test_a_line_that_differs_all_through_is_one_issue() -> None:
    score = one_part("CDEF", "GABC")
    sheet = one_part("AAAA", "GABC")

    (issue,) = issues_of(score=score, sheet=sheet)

    assert issue.issue_id == "part_sheet_note:P1-pg1-m1:s2-line4"
    assert "differs from the score in 4 places on this line (bars 1 to 2)" in issue.message
    assert fix_of(issue).description == "Take the sheet's reading in 4 places"
    assert issues_of(score=apply_suggested_fix(score=score, fix=fix_of(issue)), sheet=sheet) == ()


def test_a_difference_the_ai_judged_is_not_grouped_into_its_line() -> None:
    score = one_part("CDEF", "GABC")
    sheet = one_part("AAAA", "GABC")
    confirmed = ConfirmedPartSheet(
        source_number=2, name="soprano.pdf", part_id=ElementId("P1"), sheet_score=sheet
    )
    judged = differences_to_judge(score=score, sheet=confirmed, decided_issue_ids=frozenset())[0]
    layer = PartSheetComparisonLayer(
        sheets=(confirmed,), judged_issue_ids=frozenset({judged.issue_id})
    )

    issues = layer.find_issues(score)

    assert len(issues) == 4
    assert judged.issue_id in {issue.issue_id for issue in issues}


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


@pytest.mark.parametrize(
    ("score_measure", "sheet_measure"),
    [("CDEF", "CDEFG"), ("CDEF", "CDGEF"), ("CDEF", "CDF")],
)
def test_added_and_removed_notes_are_not_given_to_the_ai(
    score_measure: str, sheet_measure: str
) -> None:
    assert judged(score=one_part(score_measure), sheet=one_part(sheet_measure)) == []


def test_a_line_the_user_decided_on_is_not_given_to_the_ai() -> None:
    score = one_part("CDEF", "GABC")
    sheet = one_part("AAAA", "GABC")

    decided = ("part_sheet_note:P1-pg1-m1:s2-line4",)

    assert judged(score=score, sheet=sheet, decided=decided) == []
