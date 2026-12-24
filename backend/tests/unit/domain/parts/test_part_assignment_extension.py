from dataclasses import replace

import pytest

from app.domain.parts.part_assignment import (
    PartAssignment,
    StaffPosition,
    SurveyNotice,
)
from app.domain.parts.part_assignment_extension import (
    extended_part_assignment,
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
from app.domain.score.basics.signatures import (
    Clef,
)


def reading(*, page: int, staff: int, label: str | None = None) -> StaffReading:
    """A staff of four measures with one voice."""
    return StaffReading(
        position=StaffPosition(page_number=page, system_number=1, staff_number=staff),
        part_label=label,
        clef=None,
        measure_count=4,
        measures_with_notes_count=4,
        two_voice_measure_count=0,
        brace_group=None,
    )


def shared_reading(*, page: int, staff: int) -> StaffReading:
    """A staff whose measures all hold two voices."""
    return replace(reading(page=page, staff=staff), two_voice_measure_count=4)


def assignment_of(*readings: StaffReading) -> PartAssignment:
    return part_assignment_from_mapping(mapping=staff_mapping_from_readings(readings))


def part_ids_at(assignment: PartAssignment, position: StaffPosition) -> list[str]:
    [staff] = [a for a in assignment.staff_assignments if a.position == position]
    return [voice.part_id for voice in staff.voices]


def test_new_staves_on_known_lines_take_their_parts() -> None:
    earlier = (
        shared_reading(page=2, staff=1),
        shared_reading(page=2, staff=2),
    )
    first_assignment = assignment_of(*earlier)
    retried = (reading(page=1, staff=1), reading(page=1, staff=2))

    extended = extended_part_assignment(
        first_assignment=first_assignment, readings=(*earlier, *retried)
    )

    assert [part.element_id for part in extended.parts] == ["P1", "P2", "P3", "P4"]
    for position in (reading.position for reading in retried):
        earlier_position = StaffPosition(
            page_number=2, system_number=1, staff_number=position.staff_number
        )
        assert part_ids_at(extended, position) == part_ids_at(first_assignment, earlier_position)


def test_a_staff_on_a_new_line_gets_parts_after_the_existing_ones() -> None:
    earlier = (reading(page=1, staff=1, label="Alto"),)
    retried = (
        reading(page=2, staff=1, label="Soprano"),
        reading(page=2, staff=2, label="Alto"),
    )

    extended = extended_part_assignment(
        first_assignment=assignment_of(*earlier), readings=(*earlier, *retried)
    )

    assert [(part.element_id, part.name) for part in extended.parts] == [
        ("P1", "Alto"),
        ("P2", "Soprano"),
    ]
    assert part_ids_at(extended, retried[1].position) == ["P1", "P1"]


def test_a_part_without_a_label_takes_the_name_printed_on_a_retried_page() -> None:
    earlier = (reading(page=2, staff=1),)
    retried = (reading(page=1, staff=1, label="Soprano"),)

    extended = extended_part_assignment(
        first_assignment=assignment_of(*earlier), readings=(*earlier, *retried)
    )

    assert [(part.element_id, part.name) for part in extended.parts] == [("P1", "Soprano")]


def voices_in_system(assignment: PartAssignment, *, page: int) -> list[tuple[str, int]]:
    return [
        (voice.part_id, voice.voice_number_in_part)
        for staff in assignment.staff_assignments
        if staff.position.page_number == page
        for voice in staff.voices
    ]


@pytest.mark.parametrize(
    ("second_page_clefs", "third_page_clefs", "retried_labels"),
    [
        ((Clef.TREBLE, Clef.TREBLE), (Clef.BASS, Clef.BASS), ("S", "A", "T", "B")),
        ((Clef.TREBLE,), (Clef.BASS,), (None, None)),
    ],
)
def test_two_staves_of_a_system_never_share_a_voice_of_a_part(
    second_page_clefs: tuple[Clef, ...],
    third_page_clefs: tuple[Clef, ...],
    retried_labels: tuple[str | None, ...],
) -> None:
    earlier = tuple(
        replace(reading(page=page, staff=staff), clef=clef)
        for page, clefs in ((2, second_page_clefs), (3, third_page_clefs))
        for staff, clef in enumerate(clefs, start=1)
    )
    retried_clefs = (*second_page_clefs, *third_page_clefs)
    retried = tuple(
        replace(reading(page=1, staff=staff, label=label), clef=clef)
        for staff, (label, clef) in enumerate(
            zip(retried_labels, retried_clefs, strict=True), start=1
        )
    )

    extended = extended_part_assignment(
        first_assignment=assignment_of(*earlier), readings=(*earlier, *retried)
    )

    voices = voices_in_system(extended, page=1)
    assert len(voices) == len(set(voices))


def test_a_retried_page_never_gives_two_parts_the_same_name() -> None:
    earlier = (shared_reading(page=2, staff=1),)
    retried = (reading(page=1, staff=1, label="Soprano"),)

    extended = extended_part_assignment(
        first_assignment=assignment_of(*earlier), readings=(*earlier, *retried)
    )

    names = [part.name for part in extended.parts]
    assert len(names) == len(set(names))


def test_the_survey_notice_stays_after_a_retry() -> None:
    first_assignment = replace(
        assignment_of(reading(page=1, staff=1)), survey_notice=SurveyNotice.NO_SURVEY
    )

    extended = extended_part_assignment(
        first_assignment=first_assignment,
        readings=[reading(page=1, staff=1), reading(page=2, staff=1)],
    )

    assert extended.survey_notice is SurveyNotice.NO_SURVEY
