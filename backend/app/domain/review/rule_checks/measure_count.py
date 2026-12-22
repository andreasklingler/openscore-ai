"""Check: a part must have as many bars in a system as the page image shows bar lines for.

The AI can merge two bars into one or split one in two. The bar lines found by image analysis
are independent of its reading. The check only speaks where all staves of a system agree on the
number of bars; where they disagree, the bar lines were probably not all found.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext
from app.domain.score.measure import Measure
from app.domain.score.provenance import ProvenanceOrigin
from app.domain.score.score_position import MEASURE_START, ScorePosition
from app.domain.sheet.layout import PageLayout

MEASURE_COUNT_CHECK_NAME = "measure_count"
MEASURE_COUNT_FINDING_KEY = "bars"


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
    another number of systems was read than found, and systems that hold padded measures.
    The measures a multi-measure rest was expanded into share their box, so they count as the
    one bar they are on the page.

    Args:
        context: The score, settings, page layouts and views to check.

    Returns:
        One measure issue per part and system, on the part's first measure of the system.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        readings = tuple(_system_readings(part_views.part.measures))
        for reading in readings:
            expected_count = _bar_count_on_page(context=context, reading=reading, others=readings)
            if expected_count is None:
                continue
            read_count = len({measure.provenance.bounding_box for measure in reading.measures})
            if read_count != expected_count:
                issues.append(
                    _count_issue(
                        reading=reading, read_count=read_count, expected_count=expected_count
                    )
                )
    return tuple(issues)


def _system_readings(measures: tuple[Measure, ...]) -> Iterator[_SystemReading]:
    for (page_number, system_number), group in groupby(
        measures,
        key=lambda measure: (measure.provenance.page_number, measure.provenance.system_number),
    ):
        if system_number is not None:
            yield _SystemReading(
                page_number=page_number, system_number=system_number, measures=tuple(group)
            )


def _bar_count_on_page(
    *, context: CheckContext, reading: _SystemReading, others: tuple[_SystemReading, ...]
) -> int | None:
    """The bars the image shows for the system, or `None` where that cannot be told."""
    layout = context.page_layouts.get(reading.page_number)
    if layout is None or not layout.bar_lines_were_searched:
        return None
    if any(measure.provenance.origin is not ProvenanceOrigin.READ for measure in reading.measures):
        return None
    systems_read = {
        other.system_number for other in others if other.page_number == reading.page_number
    }
    if not _has_systems(layout=layout, system_numbers=systems_read):
        return None
    system = layout.systems[reading.system_number - 1]
    counts = {staff.measure_count for staff in system.staves}
    return counts.pop() if len(counts) == 1 else None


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
        f"The page shows {expected_count} bars in the system that starts here, but "
        f"{read_count} were read. Check for merged or split bars."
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
