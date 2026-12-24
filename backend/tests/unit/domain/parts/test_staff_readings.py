import pytest

from app.domain.parts.part_assignment import (
    StaffPosition,
)
from app.domain.parts.staff_readings import (
    StaffReading,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


def reading(*, measure_count: int, two_voice_measure_count: int) -> StaffReading:
    return StaffReading(
        position=StaffPosition(page_number=1, system_number=1, staff_number=1),
        measure_count=measure_count,
        measures_with_notes_count=measure_count,
        two_voice_measure_count=two_voice_measure_count,
    )


def test_every_measure_may_hold_two_voices() -> None:
    assert reading(measure_count=3, two_voice_measure_count=3).two_voice_measure_count == 3


@pytest.mark.parametrize(("measure_count", "two_voice_measure_count"), [(3, 4), (3, -1), (-1, 0)])
def test_impossible_counts_are_rejected(measure_count: int, two_voice_measure_count: int) -> None:
    with pytest.raises(InvalidDomainValueError):
        reading(measure_count=measure_count, two_voice_measure_count=two_voice_measure_count)


def test_notes_cannot_be_in_more_measures_than_were_read() -> None:
    with pytest.raises(InvalidDomainValueError):
        StaffReading(
            position=StaffPosition(page_number=1, system_number=1, staff_number=1),
            measure_count=2,
            measures_with_notes_count=3,
            two_voice_measure_count=0,
        )


def test_two_voices_only_in_measures_with_notes() -> None:
    with pytest.raises(InvalidDomainValueError):
        StaffReading(
            position=StaffPosition(page_number=1, system_number=1, staff_number=1),
            measure_count=2,
            measures_with_notes_count=1,
            two_voice_measure_count=2,
        )
