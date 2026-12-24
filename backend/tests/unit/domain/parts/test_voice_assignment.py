from collections.abc import Sequence
from dataclasses import dataclass, replace

import pytest

from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffPosition,
)
from app.domain.parts.staff_mapping import (
    staff_mapping_from_readings,
)
from app.domain.parts.staff_readings import (
    StaffReading,
)
from app.domain.parts.voice_assignment import (
    part_assignment_from_mapping,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.layout import (
    BraceGroup,
)
from app.domain.sheet.staff_layout_choice import (
    StaffChoice,
    StaffLayoutChoice,
    StaffSharing,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Staff:
    label: str | None = None
    two_voices: int = 0
    with_notes: int = 4
    braced: tuple[int, int] | None = None


def _system(staves: Sequence[_Staff]) -> list[StaffReading]:
    return [
        StaffReading(
            position=StaffPosition(page_number=1, system_number=1, staff_number=number),
            part_label=staff.label,
            measure_count=8,
            measures_with_notes_count=staff.with_notes,
            two_voice_measure_count=staff.two_voices,
            brace_group=None
            if staff.braced is None
            else BraceGroup(first_staff_number=staff.braced[0], last_staff_number=staff.braced[1]),
        )
        for number, staff in enumerate(staves, start=1)
    ]


def _assignment(
    staves: Sequence[_Staff], *, choice: StaffLayoutChoice | None = None
) -> PartAssignment:
    mapping = staff_mapping_from_readings(_system(staves))
    return part_assignment_from_mapping(mapping=mapping, choice=choice)


def _routes(assignment: PartAssignment) -> list[list[tuple[str, int, int, int]]]:
    """Per staff: part id, read voice, voice in part, staff in part."""
    return [
        [
            (v.part_id, v.read_voice_number, v.voice_number_in_part, v.staff_number_in_part)
            for v in staff.voices
        ]
        for staff in assignment.staff_assignments
    ]


def _names(assignment: PartAssignment) -> list[str]:
    return [part.name for part in assignment.parts]


def test_two_shared_staves_without_labels_become_four_parts() -> None:
    shared = _Staff(two_voices=3)

    assignment = _assignment([shared, shared])

    assert _names(assignment) == ["Part 1", "Part 2", "Part 3", "Part 4"]
    assert _routes(assignment) == [
        [("P1", 1, 1, 1), ("P2", 2, 1, 1)],
        [("P3", 1, 1, 1), ("P4", 2, 1, 1)],
    ]


def test_long_rests_do_not_count_against_a_shared_staff() -> None:
    mostly_resting = _Staff(two_voices=2, with_notes=3)

    assignment = _assignment([mostly_resting])

    assert len(assignment.parts) == 2


def test_staff_with_two_voices_in_half_its_measures_is_one_part() -> None:
    assignment = _assignment([_Staff(label="Solo", two_voices=2)])

    assert _names(assignment) == ["Solo"]
    assert _routes(assignment) == [[("P1", 1, 1, 1), ("P1", 2, 2, 1)]]


def test_label_naming_two_singers_splits_a_staff_in_unison() -> None:
    assignment = _assignment([_Staff(label="S. A.")])

    assert _names(assignment) == ["S.", "A."]


def test_joint_choice_gives_one_part_with_both_singers() -> None:
    choice = StaffLayoutChoice(staves=(StaffChoice(staff_number=1, sharing=StaffSharing.JOINT),))

    assignment = _assignment([_Staff(label="Sopran Alt")], choice=choice)

    (part,) = assignment.parts
    assert part.name == "Sopran/Alt"
    assert part.voice_line_types == (
        VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
        VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
    )


def test_braced_staves_with_an_instrument_label_become_one_part() -> None:
    piano = _Staff(label="Klavier", two_voices=4, braced=(2, 3))
    lower = _Staff(braced=(2, 3))

    assignment = _assignment([_Staff(label="Sopran"), piano, lower])

    assert _names(assignment) == ["Sopran", "Klavier"]
    assert assignment.parts[1].instrument is Instrument.PIANO
    assert _routes(assignment)[2] == [("P2", 1, 3, 2), ("P2", 2, 4, 2)]


def test_brace_around_voice_staves_without_an_instrument_keeps_them_apart() -> None:
    braced = _Staff(braced=(1, 2))

    assignment = _assignment([braced, braced])

    assert len(assignment.parts) == 2


def test_chosen_keyboard_group_needs_no_label_and_skipped_staves_get_no_part() -> None:
    choice = StaffLayoutChoice(
        staves=(
            StaffChoice(staff_number=1, is_skipped=True),
            StaffChoice(staff_number=2, keyboard_group=1),
            StaffChoice(staff_number=3, keyboard_group=1),
        )
    )

    assignment = _assignment([_Staff(), _Staff(), _Staff()], choice=choice)

    assert _names(assignment) == ["Part 1"]
    assert assignment.skipped_positions == {
        StaffPosition(page_number=1, system_number=1, staff_number=1)
    }


def _two_system_assignment(
    *, later: Sequence[_Staff], first: Sequence[_Staff], choice: StaffLayoutChoice
) -> PartAssignment:
    later_readings = [
        replace(reading, position=replace(reading.position, system_number=2))
        for reading in _system(later)
    ]
    mapping = staff_mapping_from_readings([*_system(first), *later_readings])
    return part_assignment_from_mapping(mapping=mapping, choice=choice)


def test_first_system_choice_also_holds_for_a_later_system_that_leaves_a_line_out() -> None:
    choice = StaffLayoutChoice(staves=(StaffChoice(staff_number=2, is_skipped=True),))

    assignment = _two_system_assignment(
        first=[_Staff(label="Sopran"), _Staff(label="Tenor")],
        later=[_Staff(label="Tenor")],
        choice=choice,
    )

    assert _names(assignment) == ["Sopran"]
    assert {position.system_number for position in assignment.skipped_positions} == {1, 2}
    assert assignment.guessed_positions == frozenset()


def test_explicit_split_choice_splits_a_staff_of_one_voice() -> None:
    choice = StaffLayoutChoice(staves=(StaffChoice(staff_number=1, sharing=StaffSharing.SPLIT),))

    assignment = _assignment([_Staff(label="Sopran")], choice=choice)

    assert _names(assignment) == ["Sopran 1", "Sopran 2"]


def test_a_braced_piano_stays_one_part_when_each_staff_is_confirmed_as_one() -> None:
    choice = StaffLayoutChoice(
        staves=(
            StaffChoice(staff_number=1, sharing=StaffSharing.JOINT),
            StaffChoice(staff_number=2, sharing=StaffSharing.JOINT),
        )
    )
    braced = _Staff(label="Klavier", braced=(1, 2))

    assignment = _assignment([braced, braced], choice=choice)

    assert len(assignment.parts) == 1


def test_chosen_staff_is_not_grouped_on_the_brace_alone() -> None:
    choice = StaffLayoutChoice(staves=(StaffChoice(staff_number=1),))
    braced = _Staff(label="Klavier", braced=(1, 2))

    assignment = _assignment([braced, braced], choice=choice)

    assert len(assignment.parts) == 2


@pytest.mark.parametrize("sharing", [None, StaffSharing.SPLIT, StaffSharing.JOINT])
def test_instrument_of_a_shared_staff_is_kept(sharing: StaffSharing | None) -> None:
    choice = StaffLayoutChoice(staves=(StaffChoice(staff_number=1, sharing=sharing),))

    assignment = _assignment([_Staff(label="Fl.", two_voices=4)], choice=choice)

    assert {part.instrument for part in assignment.parts} == {Instrument.FLUTE}


@pytest.mark.parametrize(("staff_number", "keyboard_group"), [(0, None), (1, 0)])
def test_choice_numbers_start_at_one(staff_number: int, keyboard_group: int | None) -> None:
    with pytest.raises(InvalidDomainValueError):
        StaffChoice(staff_number=staff_number, keyboard_group=keyboard_group)


def test_a_staff_cannot_be_chosen_twice() -> None:
    with pytest.raises(InvalidDomainValueError):
        StaffLayoutChoice(staves=(StaffChoice(staff_number=1), StaffChoice(staff_number=1)))


@pytest.mark.parametrize(("read_voice_number", "voice_number_in_part"), [(0, 1), (1, 0)])
def test_assigned_voice_numbers_start_at_one(
    read_voice_number: int, voice_number_in_part: int
) -> None:
    with pytest.raises(InvalidDomainValueError):
        AssignedVoice(
            part_id=ElementId("P1"),
            read_voice_number=read_voice_number,
            voice_number_in_part=voice_number_in_part,
        )


@pytest.mark.parametrize(
    ("label", "transposition"),
    [
        ("Trompete in B", Transposition(diatonic_steps=-1, semitones=-2)),
        ("Horn in F", Transposition(diatonic_steps=-4, semitones=-7)),
        ("Kontrabass", Transposition(diatonic_steps=-7, semitones=-12)),
        ("Trompete", None),
        ("Violine", None),
    ],
)
def test_the_key_on_the_label_gives_the_part_its_transposition(
    label: str, transposition: Transposition | None
) -> None:
    assignment = _assignment([_Staff(label=label)])

    assert [part.transposition for part in assignment.parts] == [transposition]


@pytest.mark.parametrize(
    ("label", "expected_names"),
    [("Hörner 1.2 in F", ["Hörner 1.2 in F"]), ("Chor", ["Chor 1", "Chor 2"])],
)
def test_two_voices_on_an_instrument_staff_stay_one_part(
    label: str, expected_names: list[str]
) -> None:
    assignment = _assignment([_Staff(label=label, two_voices=4)])

    assert _names(assignment) == expected_names


@pytest.mark.parametrize("sharing", [None, StaffSharing.JOINT])
def test_braced_horn_pairs_stay_two_parts(sharing: StaffSharing | None) -> None:
    horns = [_Staff(label=label, two_voices=4, braced=(1, 2)) for label in ("Horn 1.2", "Horn 3.4")]
    choice = StaffLayoutChoice(
        staves=tuple(StaffChoice(staff_number=number, sharing=sharing) for number in (1, 2))
    )

    assert _names(_assignment(horns, choice=choice)) == ["Horn 1.2", "Horn 3.4"]
