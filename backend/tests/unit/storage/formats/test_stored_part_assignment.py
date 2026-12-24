from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.storage.formats.stored_part_assignment import (
    part_assignment_from_stored_json,
    stored_json_from_part_assignment,
)


def test_an_assignment_survives_the_trip_through_its_stored_json() -> None:
    position = StaffPosition(page_number=1, system_number=1, staff_number=1)
    assignment = PartAssignment(
        parts=(
            PartIdentity(
                element_id=ElementId("P1"),
                name="S/A",
                voice_line_types=(VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),),
                shares_staff_with=ElementId("P2"),
            ),
            PartIdentity(element_id=ElementId("P2"), name="Organ", instrument=Instrument.ORGAN),
        ),
        staff_assignments=(
            StaffAssignment(
                position=position,
                voices=(AssignedVoice(part_id=ElementId("P1"), read_voice_number=2),),
            ),
        ),
        skipped_positions=frozenset(
            {StaffPosition(page_number=1, system_number=1, staff_number=2)}
        ),
        guessed_positions=frozenset({position}),
    )

    stored_json = stored_json_from_part_assignment(assignment)

    assert part_assignment_from_stored_json(stored_json) == assignment
