"""Tests for joining the readings of a page's systems."""

import pytest

from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.sheet.layout import (
    PageLayout,
    StaffLayout,
    SystemLayout,
)
from app.domain.sheet.system_selection import (
    systems_to_read,
)
from app.llm.transcription.conversion.system_merge import (
    merged_page_output,
    shows_the_system_asked_for,
)
from app.llm.transcription.schemas.output_schema import (
    BoundingBoxOutput,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    validated_voiced,
)


def reading_of(*tops: float, title: str | None = None) -> VoicedPageOutput:
    """One note per system, numbered from 1, with its measure box starting at each height."""
    output = validated_voiced(sample_one_note_voiced_page())
    staff = output.staves[0]
    measure = staff.measures[0]
    staves = tuple(
        staff.model_copy(
            update={
                "system_number": number,
                "measures": (
                    measure.model_copy(
                        update={"box": BoundingBoxOutput(x0=0.1, y0=top, x1=0.9, y1=top + 0.01)}
                    ),
                ),
            }
        )
        for number, top in enumerate(tops, start=1)
    )
    return output.model_copy(update={"staves": staves, "title": title})


def layout_with_staff_counts(*staff_counts: int) -> PageLayout:
    systems = tuple(
        SystemLayout(
            system_number=system_number,
            staves=tuple(
                StaffLayout(
                    staff_number=number,
                    box=BoundingBox(
                        x0=0.1,
                        y0=system_number / 10 + number / 100,
                        x1=0.9,
                        y1=system_number / 10 + number / 100 + 0.005,
                    ),
                )
                for number in range(1, staff_count + 1)
            ),
        )
        for system_number, staff_count in enumerate(staff_counts, start=1)
    )
    return PageLayout(systems=systems)


def test_a_page_with_systems_alike_is_read_one_system_at_a_time() -> None:
    systems = systems_to_read(layout_with_staff_counts(2, 2))

    assert systems is not None
    assert [(system.system_number, system.is_last) for system in systems] == [(1, False), (2, True)]


@pytest.mark.parametrize("staff_counts", [(), (2,), (2, 1)])
def test_a_page_is_read_whole_where_the_systems_are_not_clear(
    staff_counts: tuple[int, ...],
) -> None:
    assert systems_to_read(layout_with_staff_counts(*staff_counts)) is None


@pytest.mark.parametrize(
    ("tops", "asked", "expected"),
    [
        ((0.11,), 1, True),
        ((), 1, False),
        ((0.11, 0.21), 1, False),
        ((0.21,), 1, False),
        ((0.11,), 2, False),
        ((0.21,), 2, True),
        ((0.21, 0.31), 2, True),
        ((0.21, 0.11), 2, False),
    ],
)
def test_an_answer_must_hold_the_system_asked_for(
    *, tops: tuple[float, ...], asked: int, expected: bool
) -> None:
    systems = systems_to_read(layout_with_staff_counts(2, 2))
    assert systems is not None

    output = reading_of(*tops)

    assert shows_the_system_asked_for(output=output, system=systems[asked - 1]) is expected


def test_systems_are_numbered_from_the_top_with_the_first_title_found() -> None:
    merged = merged_page_output((reading_of(0.11), reading_of(0.21, 0.31, title="Kyrie")))

    assert [staff.system_number for staff in merged.staves] == [1, 2, 3]
    assert merged.title == "Kyrie"
