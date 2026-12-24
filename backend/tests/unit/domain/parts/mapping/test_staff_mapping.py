from collections.abc import Sequence
from dataclasses import replace

from app.domain.parts.mapping.staff_mapping import StaffMapping, staff_mapping_from_readings
from app.domain.parts.model.part_assignment import StaffPosition
from app.domain.parts.model.staff_readings import StaffReading
from app.domain.score.basics.signatures import Clef
from app.domain.sheet.layout import BraceGroup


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


def test_singer_missing_from_the_largest_system_gets_a_line_between_its_neighbours() -> None:
    readings = [*_system(1, labels=["S.", "B."]), *_system(2, labels=["S.", "T."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(1, 1), (2, 1)], [(2, 2)], [(1, 2)]]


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


def test_largest_system_sets_the_lines_also_when_it_comes_later() -> None:
    readings = [*_system(1, labels=["B."]), *_system(2, labels=["S.", "B."])]

    mapping = staff_mapping_from_readings(readings)

    assert _places_of_lines(mapping) == [[(2, 1)], [(1, 1), (2, 2)]]
