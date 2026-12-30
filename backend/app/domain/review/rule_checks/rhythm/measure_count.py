"""Check: a part must have as many bars in a system as the page image shows bar lines for.

The AI can merge two bars into one or split one in two. The bar lines found by image analysis
are independent of its reading. The check only speaks where all staves of a system agree on the
number of bars; where they disagree, the bar lines were probably not all found.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby, pairwise
from statistics import median

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part
from app.domain.sheet.layout import PageLayout, StaffLayout

MEASURE_COUNT_CHECK_NAME = "measure_count"
MEASURE_COUNT_FINDING_KEY = "bars"
# With one staff nothing confirms that the bar lines were found right.
MINIMUM_STAVES_TO_AGREE = 2
# A first or last stretch narrower than this share of the typical bar may hold no bar: the
# signs before a start repeat, or courtesy signs at the end of a system. Not tried on real pages
# yet: a long key signature may be wider than this.
NARROW_BAR_SHARE = 0.35


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarsOnPage:
    """How many bars the image can show for a system: a narrow edge stretch may or may not be one.

    Attributes:
        fewest: Without the narrow stretches at the edges.
        most: With them.
    """

    fewest: int
    most: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _SystemReading:
    """The measures of one part that were read from one system.

    Attributes:
        page_number: The page.
        system_number: The system on the page.
        measures: The measures in order, at least one.
    """

    page_number: int
    system_number: int
    measures: tuple[Measure, ...]


def check_measure_count(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find systems where a part has another number of bars than the page image shows.

    Skipped are pages without a stored layout or whose bar lines were not searched, pages where
    another number of systems was read than found, systems of one staff or whose staves disagree,
    and systems that hold padded measures. A very narrow first or last stretch may be read as a
    bar or not.
    The measures a multi-measure rest was expanded into share their box, so they count as the
    one bar they are on the page.

    Args:
        context: The score, settings, page layouts and views to check.

    Returns:
        One measure issue per part and system, on the part's first measure of the system.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        issues.extend(_issues_of_part(context=context, part=part_views.part))
    return tuple(issues)


def _issues_of_part(*, context: CheckContext, part: Part) -> list[ReviewIssue]:
    readings = tuple(_system_readings(part.measures))
    issues: list[ReviewIssue] = []
    for reading in readings:
        if _may_have_replaced_bars(context=context, part=part, reading=reading):
            continue
        issue = _wrong_count_issue(context=context, reading=reading, others=readings)
        if issue is not None:
            issues.append(issue)
    return issues


def _may_have_replaced_bars(*, context: CheckContext, part: Part, reading: _SystemReading) -> bool:
    """Bars of an added scan next to a system may stand for some of its bars.

    Their pages have no stored layout, so such a system is not counted.
    """
    first_index = reading.measures[0].index
    last_index = reading.measures[-1].index
    with_neighbours = part.measures[max(first_index - 1, 0) : last_index + 2]
    return any(
        measure.provenance.page_number not in context.page_layouts for measure in with_neighbours
    )


def _wrong_count_issue(
    *, context: CheckContext, reading: _SystemReading, others: tuple[_SystemReading, ...]
) -> ReviewIssue | None:
    """A system is wrong if more or fewer bars were read than its image can show."""
    bars = _bars_on_page(context=context, reading=reading, others=others)
    if bars is None:
        return None
    read_count = len({measure.provenance.bounding_box for measure in reading.measures})
    is_too_many = read_count > bars.most
    is_too_few = read_count < bars.fewest
    if is_too_many or is_too_few:
        expected_count = bars.most if is_too_many else bars.fewest
        return _count_issue(reading=reading, read_count=read_count, expected_count=expected_count)
    return None


def _system_readings(measures: tuple[Measure, ...]) -> Iterator[_SystemReading]:
    for (page_number, system_number), group in groupby(
        measures,
        key=lambda measure: (measure.provenance.page_number, measure.provenance.system_number),
    ):
        if system_number is not None:
            yield _SystemReading(
                page_number=page_number, system_number=system_number, measures=tuple(group)
            )


def _bars_on_page(
    *, context: CheckContext, reading: _SystemReading, others: tuple[_SystemReading, ...]
) -> _BarsOnPage | None:
    """The image tells the bars of a system only if two or more staves all show the same number.

    It tells nothing without searched bar lines, for a system with padded measures, or where
    another number of systems was read than the image shows.
    """
    layout = context.page_layouts.get(reading.page_number)
    if layout is None or not layout.bar_lines_were_searched:
        return None
    holds_padding = any(
        measure.provenance.origin is not ProvenanceOrigin.READ for measure in reading.measures
    )
    if holds_padding:
        return None
    systems_read = {
        other.system_number for other in others if other.page_number == reading.page_number
    }
    is_every_system_read = _has_systems(layout=layout, system_numbers=systems_read)
    if not is_every_system_read:
        return None
    staves = layout.systems[reading.system_number - 1].staves
    counts = {staff.measure_count for staff in staves}
    is_agreed = len(staves) >= MINIMUM_STAVES_TO_AGREE and len(counts) == 1
    if is_agreed:
        most = counts.pop()
        narrow_count = max(_narrow_edge_count(staff) for staff in staves)
        return _BarsOnPage(fewest=most - narrow_count, most=most)
    return None


def _narrow_edge_count(staff: StaffLayout) -> int:
    """How many of the first and last stretch between bar lines are much narrower than usual."""
    edges = [staff.box.x0, *(bar_line.box.x1 for bar_line in staff.bar_lines)]
    if not staff.ends_with_bar_line:
        edges.append(staff.box.x1)
    widths = [right - left for left, right in pairwise(edges)]
    if len(widths) == 1:
        return 0
    narrow_width = NARROW_BAR_SHARE * median(widths)
    return sum(width < narrow_width for width in (widths[0], widths[-1]))


def _has_systems(*, layout: PageLayout, system_numbers: set[int]) -> bool:
    return system_numbers == {system.system_number for system in layout.systems}


def _count_issue(*, reading: _SystemReading, read_count: int, expected_count: int) -> ReviewIssue:
    first_measure = reading.measures[0]
    issue_id = issue_id_for_element(
        check_name=MEASURE_COUNT_CHECK_NAME,
        target_id=first_measure.element_id,
        finding_key=MEASURE_COUNT_FINDING_KEY,
    )
    measure_start = ScorePosition(measure_index=first_measure.index, offset=MEASURE_START)
    message = (
        f"Bars in the system that starts here: {expected_count} on the page, {read_count} read. "
        "Check for merged or split bars."
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=MEASURE_COUNT_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=first_measure.element_id,
        page_number=reading.page_number,
        position=measure_start,
        message=message,
    )
