from dataclasses import replace

from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.rule_checks.rhythm.measure_count import check_measure_count
from app.domain.score.basics.provenance import BoundingBox, ProvenanceOrigin
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.domain.sheet.layout import BarLinePosition, PageLayout, StaffLayout, SystemLayout
from tests.unit.domain.review.rule_checks.score_builders import context_of, full_measure, score_of


def bar(*, index: int, left: float, origin: ProvenanceOrigin = ProvenanceOrigin.READ) -> Measure:
    measure = full_measure(index)
    provenance = replace(
        measure.provenance,
        system_number=1,
        bounding_box=BoundingBox(x0=left, y0=0.1, x1=left + 0.1, y1=0.2),
        origin=origin,
    )
    return replace(measure, provenance=provenance)


def staff_at(
    staff_number: int, bar_line_places: tuple[float, ...], *, top: float | None = None
) -> StaffLayout:
    """A staff across the page with bar lines ending at the given places."""
    top_line = 0.1 * staff_number if top is None else top
    bar_lines = tuple(
        BarLinePosition(
            box=BoundingBox(x0=place - 0.005, y0=top_line, x1=place, y1=top_line + 0.05),
            is_joined_to_staff_below=False,
        )
        for place in bar_line_places
    )
    return StaffLayout(
        staff_number=staff_number,
        box=BoundingBox(x0=0.0, y0=top_line, x1=1.0, y1=top_line + 0.05),
        bar_lines=bar_lines,
        ends_with_bar_line=bool(bar_lines),
    )


def layout_of(*staves: StaffLayout) -> PageLayout:
    system = SystemLayout(system_number=1, staves=staves)
    return PageLayout(systems=(system,), bar_lines_were_searched=True)


def issues_of(*, score: Score, bar_counts: tuple[int, ...]) -> tuple[ReviewIssue, ...]:
    """The issues with a layout whose staves have evenly spaced bar lines for those counts."""
    staves = tuple(
        staff_at(number, tuple(n / count for n in range(1, count + 1)))
        for number, count in enumerate(bar_counts, start=1)
    )
    context = replace(context_of(score), page_layouts={1: layout_of(*staves)})
    return check_measure_count(context)


def test_fewer_bars_read_than_on_the_page_are_reported_on_the_first_bar() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.2))

    (issue,) = issues_of(score=score, bar_counts=(3, 3))

    assert issue.target_id == score.parts[0].measures[0].element_id
    assert "3 on the page" in issue.message


def test_the_expected_number_of_bars_is_no_issue() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.2))

    assert issues_of(score=score, bar_counts=(2, 2)) == ()


def test_the_bars_of_a_multi_measure_rest_count_as_the_one_on_the_page() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.0))

    assert issues_of(score=score, bar_counts=(1,)) == ()


def test_staves_that_disagree_about_the_bars_are_not_trusted() -> None:
    score = score_of(bar(index=0, left=0.0))

    assert issues_of(score=score, bar_counts=(2, 3)) == ()


def test_a_system_next_to_bars_of_an_added_scan_is_not_counted() -> None:
    added = bar(index=1, left=0.2)
    added = replace(added, provenance=replace(added.provenance, page_number=2))
    score = score_of(bar(index=0, left=0.0), added)

    assert issues_of(score=score, bar_counts=(2, 2)) == ()
