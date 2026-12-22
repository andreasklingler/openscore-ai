"""Small, valid AI outputs for tests, built as JSON-like data so tests can break one field."""

from collections.abc import Sequence

from pydantic import JsonValue

from app.domain.assembly import PartIdentity
from app.domain.pages import MultiStaffPage
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.score.element_id import ElementId, element_id_from_text
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from app.llm.transcription.voiced_page_conversion import multi_staff_page_from_voiced_output

type JsonObject = dict[str, JsonValue]


def sample_box() -> JsonObject:
    return {"x0": 0.1, "y0": 0.2, "x1": 0.3, "y1": 0.4}


def sample_note_output() -> JsonObject:
    return {
        "kind": "note",
        "pitch": "F#4",
        "note_value": "quarter",
        "dots": 0,
        "tied_to_next": False,
        "box": sample_box(),
        "confidence": 0.9,
        "alternatives": [],
    }


def sample_rest_output() -> JsonObject:
    return {
        "kind": "rest",
        "note_value": "half",
        "dots": 1,
        "is_full_measure": False,
        "box": sample_box(),
        "confidence": 0.8,
        "alternatives": [],
    }


def sample_measure_output(*, events: Sequence[JsonValue]) -> JsonObject:
    return {
        "printed_number": None,
        "time_signature": None,
        "key_signature": None,
        "clef": None,
        "multi_measure_rest_count": None,
        "box": sample_box(),
        "confidence": 0.95,
        "voices": [{"voice_number": 1, "stem_direction": None, "events": list(events)}],
    }


def sample_page_output(*, measures: Sequence[JsonValue]) -> JsonObject:
    """A page with one system of one staff, which holds the given measures."""
    staff = sample_staff_output(system_number=1, staff_number=1, measures=measures)
    return sample_multi_staff_page_output(staves=[staff])


def sample_one_note_page() -> JsonObject:
    measure = sample_measure_output(events=[sample_note_output()])
    return sample_page_output(measures=[measure])


def sample_staff_output(
    *, system_number: int, staff_number: int, measures: Sequence[JsonValue]
) -> JsonObject:
    return {
        "system_number": system_number,
        "staff_number": staff_number,
        "part_label": None,
        "measures": list(measures),
    }


def sample_multi_staff_page_output(*, staves: Sequence[JsonValue]) -> JsonObject:
    return {"title": None, "composer": None, "date_text": None, "staves": list(staves)}


def validated(page_output: JsonObject) -> VoicedPageOutput:
    return VoicedPageOutput.model_validate(page_output)


def page_from_output(*, output: VoicedPageOutput, page_number: int) -> MultiStaffPage:
    """Convert a page where staff k of every system is part `Pk`."""
    positions = [
        StaffPosition(
            page_number=page_number,
            system_number=staff.system_number,
            staff_number=staff.staff_number,
        )
        for staff in output.staves
    ]
    part_numbers = sorted({position.staff_number for position in positions})
    part_assignment = PartAssignment(
        parts=tuple(
            PartIdentity(element_id=_staff_part_id(number), name=f"Part {number}")
            for number in part_numbers
        ),
        staff_assignments=tuple(
            StaffAssignment(
                position=position,
                voices=(AssignedVoice(part_id=_staff_part_id(position.staff_number)),),
            )
            for position in positions
        ),
    )
    return multi_staff_page_from_voiced_output(
        output=output, page_number=page_number, part_assignment=part_assignment
    )


def _staff_part_id(staff_number: int) -> ElementId:
    return element_id_from_text(f"P{staff_number}")
