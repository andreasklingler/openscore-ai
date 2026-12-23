"""Tests for cutting a page into one band per system."""

import pytest

from app.domain.score.provenance import BoundingBox
from app.domain.sheet.layout import PageLayout, StaffLayout, SystemLayout
from app.domain.sheet.system_bands import system_bands


def system(*, system_number: int, tops: tuple[float, ...]) -> SystemLayout:
    staves = tuple(
        StaffLayout(staff_number=number, box=BoundingBox(x0=0.1, y0=top, x1=0.9, y1=top + 0.05))
        for number, top in enumerate(tops, start=1)
    )
    return SystemLayout(system_number=system_number, staves=staves)


def two_system_layout() -> PageLayout:
    return PageLayout(
        systems=(
            system(system_number=1, tops=(0.1, 0.2)),
            system(system_number=2, tops=(0.6, 0.7)),
        )
    )


def test_neighbouring_bands_both_keep_the_whole_gap_between_their_systems() -> None:
    bands = system_bands(two_system_layout())

    assert bands is not None
    first, second = bands
    assert (first.top, first.bottom) == (0.0, 0.6)
    assert (second.top, second.bottom) == (0.25, 1.0)


def test_each_band_has_its_system_placed_within_the_band() -> None:
    bands = system_bands(two_system_layout())

    assert bands is not None
    (band_system,) = bands[1].layout.systems
    assert band_system.system_number == 1
    assert band_system.staves[0].box.y0 == pytest.approx((0.6 - 0.25) / 0.75)


@pytest.mark.parametrize(
    "page_layout",
    [
        None,
        PageLayout(systems=()),
        PageLayout(systems=(system(system_number=1, tops=(0.1,)),)),
        PageLayout(
            systems=(
                system(system_number=1, tops=(0.1, 0.2)),
                system(system_number=2, tops=(0.6,)),
            )
        ),
        PageLayout(
            systems=(
                system(system_number=1, tops=(0.1, 0.4)),
                system(system_number=2, tops=(0.42, 0.7)),
            )
        ),
    ],
)
def test_a_page_is_not_cut_where_the_systems_are_not_clear(page_layout: PageLayout | None) -> None:
    assert system_bands(page_layout) is None
