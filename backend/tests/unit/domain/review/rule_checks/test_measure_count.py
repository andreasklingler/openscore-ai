from dataclasses import replace

from app.domain.review.issues import ReviewIssue
from app.domain.review.rule_checks.measure_count import check_measure_count
from app.domain.score.measure import Measure
from app.domain.score.provenance import BoundingBox, ProvenanceOrigin
from app.domain.score.score import Score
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


def staff(*, staff_number: int, bar_count: int) -> StaffLayout:
    top = 0.1 * staff_number
    bar_lines = tuple(
        BarLinePosition(
            box=BoundingBox(x0=0.1 * n, y0=top, x1=0.1 * n + 0.01, y1=top + 0.05),
            is_joined_to_staff_below=False,
        )
        for n in range(1, bar_count + 1)
    )
    return StaffLayout(
        staff_number=staff_number,
        box=BoundingBox(x0=0.0, y0=top, x1=1.0, y1=top + 0.05),
        bar_lines=bar_lines,
        ends_with_bar_line=True,
    )


def issues_of(*, score: Score, bar_counts: tuple[int, ...]) -> tuple[ReviewIssue, ...]:
    staves = tuple(
        staff(staff_number=number, bar_count=bar_count)
        for number, bar_count in enumerate(bar_counts, start=1)
    )
    layout = PageLayout(
        systems=(SystemLayout(system_number=1, staves=staves),), bar_lines_were_searched=True
    )
    context = replace(context_of(score), page_layouts={1: layout})
    return check_measure_count(context)


def test_fewer_bars_read_than_on_the_page_are_reported_on_the_first_bar() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.2))

    (issue,) = issues_of(score=score, bar_counts=(3, 3))

    assert issue.target_id == score.parts[0].measures[0].element_id
    assert "shows 3 bars" in issue.message


def test_the_expected_number_of_bars_is_no_issue() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.2))

    assert issues_of(score=score, bar_counts=(2, 2)) == ()


def test_the_bars_of_a_multi_measure_rest_count_as_the_one_on_the_page() -> None:
    score = score_of(bar(index=0, left=0.0), bar(index=1, left=0.0))

    assert issues_of(score=score, bar_counts=(1,)) == ()


def test_staves_that_disagree_about_the_bars_are_not_trusted() -> None:
    score = score_of(bar(index=0, left=0.0))

    assert issues_of(score=score, bar_counts=(2, 3)) == ()


def test_a_system_with_a_padded_bar_is_skipped() -> None:
    score = score_of(bar(index=0, left=0.0, origin=ProvenanceOrigin.PADDED))

    assert issues_of(score=score, bar_counts=(3,)) == ()


def test_checks_without_a_stored_layout_say_nothing() -> None:
    score = score_of(bar(index=0, left=0.0))

    assert check_measure_count(context_of(score)) == ()
