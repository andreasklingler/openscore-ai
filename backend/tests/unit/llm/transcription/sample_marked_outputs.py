"""AI output with marks (schema version 5) for tests."""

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
    element_id_from_text,
)
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    sample_multi_staff_page_output,
    sample_staff_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_voice_output,
    sample_voiced_measure_output,
    sample_voiced_page_output,
)


def sample_signs_output() -> JsonObject:
    """No special bar line and no jump sign."""
    return {
        "closing_bar_line": None,
        "has_segno": False,
        "starts_coda": False,
        "leaves_for_coda": False,
        "ends_at_fine": False,
        "jump": None,
    }


def sample_marked_voice_output(*, events: list[JsonObject], marks: list[JsonObject]) -> JsonObject:
    """Voice 1 with its events and the marks on them."""
    voice = sample_voice_output(voice_number=1, events=events)
    voice["marks"] = [*marks]
    voice["tuplets"] = []
    return voice


def sample_marked_measure_output(
    *,
    voice: JsonObject,
    directions: list[JsonObject],
    multi_measure_rest_count: int | None = None,
) -> JsonObject:
    """One measure holding the voice and directions."""
    measure = sample_voiced_measure_output(voices=[voice])
    measure["directions"] = [*directions]
    measure["repeat"] = {"starts_repeat": False, "ends_repeat": False, "ending_numbers": []}
    measure["signs"] = sample_signs_output()
    measure["multi_measure_rest_count"] = multi_measure_rest_count
    return measure


def sample_marked_staff_page_output(*, measures: list[JsonObject]) -> JsonObject:
    """A page of one staff with these measures."""
    return sample_voiced_page_output(measures=measures)


def sample_marked_page_output(
    *,
    voice: JsonObject,
    directions: list[JsonObject],
    multi_measure_rest_count: int | None = None,
) -> JsonObject:
    """A page of one staff with one measure holding the voice and directions."""
    measure = sample_marked_measure_output(
        voice=voice, directions=directions, multi_measure_rest_count=multi_measure_rest_count
    )
    return sample_marked_staff_page_output(measures=[measure])


def whole_staff_assignment(*, page_count: int) -> PartAssignment:
    """One part that sings the one staff of each page."""
    part_id = element_id_from_text("P1")
    return PartAssignment(
        parts=(PartIdentity(element_id=part_id, name="Sopran"),),
        staff_assignments=tuple(
            StaffAssignment(
                position=StaffPosition(page_number=page_number, system_number=1, staff_number=1),
                voices=(
                    AssignedVoice(part_id=part_id, read_voice_number=1, voice_number_in_part=1),
                ),
            )
            for page_number in range(1, page_count + 1)
        ),
    )


def split_staff_assignment() -> PartAssignment:
    """The one staff of page 1, split into a soprano and an alto part."""
    soprano_id = element_id_from_text("P1")
    alto_id = element_id_from_text("P2")
    voices = (
        AssignedVoice(part_id=soprano_id, read_voice_number=1, voice_number_in_part=1),
        AssignedVoice(part_id=alto_id, read_voice_number=2, voice_number_in_part=1),
    )
    position = StaffPosition(page_number=1, system_number=1, staff_number=1)
    return PartAssignment(
        parts=(
            PartIdentity(element_id=soprano_id, name="Sopran"),
            PartIdentity(element_id=alto_id, name="Alt"),
        ),
        staff_assignments=(StaffAssignment(position=position, voices=voices),),
    )


def sample_two_staff_page_output(*, upper: JsonObject, lower: JsonObject) -> JsonObject:
    """A page with one system of two staves, each holding one measure."""
    staves = [
        sample_staff_output(system_number=1, staff_number=1, measures=[upper]),
        sample_staff_output(system_number=1, staff_number=2, measures=[lower]),
    ]
    return sample_multi_staff_page_output(staves=staves)


def keyboard_assignment() -> PartAssignment:
    """One part on the two staves of page 1; the lower staff is voice 2 of the part."""
    part_id = element_id_from_text("P1")
    return PartAssignment(
        parts=(PartIdentity(element_id=part_id, name="Klavier"),),
        staff_assignments=tuple(
            StaffAssignment(
                position=StaffPosition(page_number=1, system_number=1, staff_number=number),
                voices=(
                    AssignedVoice(
                        part_id=part_id,
                        read_voice_number=1,
                        voice_number_in_part=number,
                        staff_number_in_part=number,
                    ),
                ),
            )
            for number in (1, 2)
        ),
    )
