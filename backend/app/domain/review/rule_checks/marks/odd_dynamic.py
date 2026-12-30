"""Check: where several parts print a dynamic at the same time, one alone should not differ."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import (
    ODD_DYNAMIC_CHECK_NAME,
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.score.marks.directions import Dynamic, DynamicMark
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part

# With two parts, which of them is wrong can't be told.
_PARTS_TO_COMPARE = 3
# One part often has these alone.
_ACCENTS = frozenset({Dynamic.SF, Dynamic.SFZ, Dynamic.FP})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Time:
    measure_index: int
    offset: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartDynamic:
    measure: Measure
    dynamic: Dynamic


def check_odd_dynamic(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find a dynamic that differs from the one all other parts print at the same time.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per such dynamic.
    """
    issues: list[ReviewIssue] = []
    for time, dynamics in _dynamics_by_time(context).items():
        if len(dynamics) >= _PARTS_TO_COMPARE:
            issues.extend(_odd_one_issues(time=time, dynamics=dynamics))
    return tuple(issues)


def _dynamics_by_time(context: CheckContext) -> dict[_Time, list[_PartDynamic]]:
    """The first dynamic of every part at every time."""
    dynamics_by_time: defaultdict[_Time, list[_PartDynamic]] = defaultdict(list)
    for part in context.score.parts:
        for time, part_dynamic in _first_dynamics_of(part).items():
            dynamics_by_time[time].append(part_dynamic)
    return dynamics_by_time


def _first_dynamics_of(part: Part) -> dict[_Time, _PartDynamic]:
    first_in_part: dict[_Time, _PartDynamic] = {}
    for measure in part.measures:
        for time, dynamic in _dynamics_of(measure):
            first_in_part.setdefault(time, _PartDynamic(measure=measure, dynamic=dynamic))
    return first_in_part


def _dynamics_of(measure: Measure) -> Iterator[tuple[_Time, Dynamic]]:
    for direction in measure.directions:
        if isinstance(direction, DynamicMark) and direction.dynamic not in _ACCENTS:
            time = _Time(measure_index=measure.index, offset=direction.place.offset)
            yield time, direction.dynamic


def _odd_one_issues(*, time: _Time, dynamics: list[_PartDynamic]) -> Iterator[ReviewIssue]:
    counts = Counter(each.dynamic for each in dynamics)
    usual, usual_count = counts.most_common(1)[0]
    is_one_alone = usual_count == len(dynamics) - 1
    if not is_one_alone:
        return
    odd_one = next(each for each in dynamics if each.dynamic != usual)
    message = f"This dynamic is {odd_one.dynamic}, but the other parts have {usual} here."
    yield _issue(odd_one=odd_one, time=time, message=message)


def _issue(*, odd_one: _PartDynamic, time: _Time, message: str) -> ReviewIssue:
    measure = odd_one.measure
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=ODD_DYNAMIC_CHECK_NAME,
            target_id=measure.element_id,
            finding_key=f"at{time.offset.numerator}of{time.offset.denominator}",
        ),
        check_name=ODD_DYNAMIC_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        message=message,
    )
