from dataclasses import replace

import pytest

from app.domain.review.rule_checks.marks.odd_dynamic import check_odd_dynamic
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.directions import DirectionPlace, Dynamic, DynamicMark
from app.domain.score.model.measure import Voice
from app.domain.score.model.score import Part
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    score_of,
)


def _part_with_dynamic(*, number: int, dynamic: Dynamic) -> Part:
    mark = DynamicMark(place=DirectionPlace(), dynamic=dynamic)
    measure = replace(full_measure(0), directions=(mark,))
    part = score_of(measure).parts[0]
    measure_id = element_id_from_text(f"P{number}-pg1-m1")
    moved = replace(measure, element_id=measure_id, voices=(Voice(voice_number=1, events=()),))
    return replace(part, element_id=element_id_from_text(f"P{number}"), measures=(moved,))


@pytest.mark.parametrize(
    ("dynamics", "found"),
    [
        ((Dynamic.F, Dynamic.P, Dynamic.F), ["P2-pg1-m1"]),
        ((Dynamic.F, Dynamic.P), []),
        ((Dynamic.F, Dynamic.F, Dynamic.P, Dynamic.P), []),
    ],
)
def test_one_dynamic_that_differs_from_all_others_is_reported(
    dynamics: tuple[Dynamic, ...], found: list[str]
) -> None:
    parts = tuple(
        _part_with_dynamic(number=number, dynamic=dynamic)
        for number, dynamic in enumerate(dynamics, start=1)
    )
    score = replace(score_of(full_measure(0)), parts=parts)

    issues = check_odd_dynamic(context_of(score))

    assert [issue.target_id for issue in issues] == found
