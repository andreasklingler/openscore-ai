from collections.abc import Sequence
from dataclasses import replace

import pytest

from app.domain.parts.part_assignment import (
    StaffPosition,
)
from app.domain.parts.staff_mapping import (
    StaffMapping,
    staff_mapping_from_readings,
)
from app.domain.parts.staff_readings import (
    StaffReading,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.layout import (
    BraceGroup,
)


def _system(
    number: int, *, labels: Sequence[str | None], clefs: Sequence[Clef | None] = ()
) -> list[StaffReading]:
    """One system on page 1 with a staff per label."""
    return [
        StaffReading(
            position=StaffPosition(page_number=1, system_number=number, staff_number=staff_number),
            part_label=label,
            clef=clefs[staff_number - 1] if clefs else None,
            measure_count=4,
            measures_with_notes_count=4,
            two_voice_measure_count=0,
        )
        for staff_number, label in enumerate(labels, start=1)
    ]


def _places_of_lines(mapping: StaffMapping) -> list[list[tuple[int, int]]]:
    """Per line the (system, staff) numbers of its staves."""
    return [
        [(staff.position.system_number, staff.position.staff_number) for staff in line.staves]
        for line in mapping.lines
    ]


def test_systems_with_all_staves_are_mapped_by_position() -> None:
    readings = [*_system(1, labels=[None, None]), *_system(2, labels=[None, None])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2), (2, 2)]]
    assert mapping.guessed_positions == frozenset()


def test_labels_place_the_staves_of_a_system_that_leaves_one_out() -> None:
    readings = [
        *_system(1, labels=["Sopran", "Alt", "Tenor"]),
        *_system(2, labels=["S.", "Ten."]),
    ]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2)], [(1, 3), (2, 2)]]
    assert mapping.guessed_positions == frozenset()


def test_clefs_place_the_staves_of_a_short_system() -> None:
    readings = [
        *_system(1, labels=[None, None, None], clefs=[Clef.TREBLE, Clef.ALTO, Clef.BASS]),
        *_system(2, labels=[None, None], clefs=[Clef.TREBLE, Clef.BASS]),
    ]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2)], [(1, 3), (2, 2)]]
    assert mapping.guessed_positions == frozenset()


def test_staff_that_fits_two_lines_is_reported_as_a_guess() -> None:
    readings = [*_system(1, labels=[None, None]), *_system(2, labels=[None])]

    mapping = staff_mapping_from_readings(readings)

    guessed = StaffPosition(page_number=1, system_number=2, staff_number=1)
    assert mapping.guessed_positions == frozenset({guessed})
    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2)]]


def test_previous_system_decides_between_equally_fitting_lines() -> None:
    readings = [
        *_system(1, labels=["S.", "A.", "T."]),
        *_system(2, labels=["A.", "T."]),
        *_system(3, labels=[None, None]),
    ]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping)[1] == [(1, 2), (2, 1), (3, 1)]
    assert mapping.guessed_positions == frozenset()


def test_singer_missing_from_the_largest_system_gets_a_line_between_its_neighbours() -> None:
    readings = [*_system(1, labels=["S.", "B."]), *_system(2, labels=["S.", "T."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(2, 2)], [(1, 2)]]


def test_new_line_above_all_placed_staves_goes_directly_above_them() -> None:
    readings = [*_system(1, labels=["S.", "A.", "B."]), *_system(2, labels=["T.", "B."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1)], [(1, 2)], [(2, 1)], [(1, 3), (2, 2)]]


def test_label_without_a_number_fits_a_numbered_one() -> None:
    readings = [*_system(1, labels=["Sopran 1", "Alt"]), *_system(2, labels=["S.", "A."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2), (2, 2)]]


def test_swapped_labels_are_reported_as_guesses() -> None:
    readings = [*_system(1, labels=["S.", "A."]), *_system(2, labels=["A.", "S."])]

    mapping = staff_mapping_from_readings(readings)

    assert {position.staff_number for position in mapping.guessed_positions} == {1, 2}


def test_clef_of_an_earlier_system_does_not_override_a_later_reference_system() -> None:
    readings = [
        *_system(1, labels=["T."], clefs=[Clef.BASS]),
        *_system(2, labels=["S.", "T."], clefs=[Clef.TREBLE, Clef.TREBLE]),
        *_system(3, labels=[None], clefs=[Clef.TREBLE]),
    ]

    mapping = staff_mapping_from_readings(readings)

    assert {position.system_number for position in mapping.guessed_positions} == {3}


def test_brace_places_the_staff_of_a_short_system() -> None:
    brace_group = BraceGroup(first_staff_number=2, last_staff_number=3)
    full_system = _system(1, labels=[None, None, None])
    braced_system = [
        full_system[0],
        *(replace(s, brace_group=brace_group) for s in full_system[1:]),
    ]
    (single_staff,) = _system(2, labels=[None])

    mapping = staff_mapping_from_readings([*braced_system, single_staff])

    assert _places_of_lines(mapping)[0] == [(1, 1), (2, 1)]
    assert mapping.guessed_positions == frozenset()


@pytest.mark.parametrize(
    ("first_labels", "later_labels", "lines"),
    [
        (["S.", "A."], ["T.", "B."], [[(1, 1)], [(1, 2)], [(2, 1)], [(2, 2)]]),
        (["T.", "B."], ["S.", "A."], [[(2, 1)], [(2, 2)], [(1, 1)], [(1, 2)]]),
    ],
)
def test_system_with_only_new_singers_is_ordered_by_voice(
    first_labels: list[str], later_labels: list[str], lines: list[list[tuple[int, int]]]
) -> None:
    readings = [*_system(1, labels=first_labels), *_system(2, labels=later_labels)]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == lines
    assert mapping.guessed_positions == frozenset()


def test_unreadable_label_of_an_earlier_system_does_not_hide_a_voice_label() -> None:
    readings = [
        *_system(1, labels=["Aft"], clefs=[Clef.BASS]),
        *_system(2, labels=["S.", "A."]),
        *_system(3, labels=["S.", "T."]),
    ]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1), (3, 1)], [(3, 2)], [(2, 2)]]


def test_text_that_names_no_singer_does_not_open_a_new_line() -> None:
    readings = [*_system(1, labels=["Sopran", "Alt"]), *_system(2, labels=["Sopr", "Aft"])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(1, 2), (2, 2)]]


def test_largest_system_sets_the_lines_also_when_it_comes_later() -> None:
    readings = [*_system(1, labels=["B."]), *_system(2, labels=["S.", "B."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(2, 1)], [(1, 1), (2, 2)]]


def test_sheet_without_staves_has_no_lines() -> None:
    assert staff_mapping_from_readings([]) == StaffMapping(lines=())


def test_a_staff_listed_twice_is_rejected() -> None:
    readings = [*_system(1, labels=["S."]), *_system(1, labels=["S."])]

    with pytest.raises(InvalidDomainValueError):
        staff_mapping_from_readings(readings)
