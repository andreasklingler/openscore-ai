"""Summarise each staff of an AI output with voices (schema 4) as a `StaffReading`.

Pure, without I/O. The brace groups come from the page layout, not from the AI.
"""

from app.domain.parts.part_assignment import (
    StaffPosition,
)
from app.domain.parts.staff_readings import (
    StaffReading,
)
from app.domain.sheet.layout import (
    BraceGroup,
    PageLayout,
)
from app.llm.transcription.conversion.measure_column_layout import (
    ReadStaff,
    read_staff_from_output,
)
from app.llm.transcription.schemas.output_schema import (
    RestOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    staff_outputs_by_system,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedMeasureOutput,
    VoicedPageOutput,
)

VOICES_ON_A_SHARED_STAFF = 2


def staff_readings_from_output(
    *, output: VoicedPageOutput, page_number: int, page_layout: PageLayout | None
) -> tuple[StaffReading, ...]:
    """Summarise every staff of a page.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.
        page_layout: The layout image analysis found, or None; only its brace groups are used.

    Returns:
        One reading per staff: systems from the top, staves from the top in each.
    """
    readings: list[StaffReading] = []
    for staff_outputs in staff_outputs_by_system(staves=output.staves):
        for staff_output in staff_outputs:
            position = StaffPosition(
                page_number=page_number,
                system_number=staff_output.system_number,
                staff_number=staff_output.staff_number,
            )
            read_staff = read_staff_from_output(
                staff_output=staff_output, measure_outputs=staff_output.measures
            )
            brace_group = _brace_group_at(position=position, page_layout=page_layout)
            reading = _staff_reading(
                position=position, read_staff=read_staff, brace_group=brace_group
            )
            readings.append(reading)
    return tuple(readings)


def _staff_reading(
    *,
    position: StaffPosition,
    read_staff: ReadStaff[VoicedMeasureOutput],
    brace_group: BraceGroup | None,
) -> StaffReading:
    """Count the measures and voices of one staff and take its first printed clef."""
    printed_clefs = [measure.clef for measure in read_staff.measure_outputs if measure.clef]
    measures_with_notes = [
        measure for measure in read_staff.measure_outputs if _holds_notes(measure)
    ]
    two_voice_measures = [measure for measure in measures_with_notes if _holds_two_voices(measure)]
    return StaffReading(
        position=position,
        part_label=read_staff.part_label,
        clef=printed_clefs[0] if printed_clefs else None,
        measure_count=len(read_staff.measure_outputs),
        measures_with_notes_count=len(measures_with_notes),
        two_voice_measure_count=len(two_voice_measures),
        brace_group=brace_group,
    )


def _holds_notes(measure_output: VoicedMeasureOutput) -> bool:
    """Whether any voice of the measure holds a note or chord, not only rests."""
    return any(
        not isinstance(event, RestOutput)
        for voice in measure_output.voices
        for event in voice.events
    )


def _holds_two_voices(measure_output: VoicedMeasureOutput) -> bool:
    """Whether two voices of the measure hold music; an empty second voice does not count."""
    voices_with_events = [voice for voice in measure_output.voices if voice.events]
    return len(voices_with_events) == VOICES_ON_A_SHARED_STAFF


def _brace_group_at(
    *, position: StaffPosition, page_layout: PageLayout | None
) -> BraceGroup | None:
    """Find the brace group holding a staff. The AI may have read staves the layout lacks."""
    if page_layout is None:
        return None
    brace_groups = [
        brace_group
        for system in page_layout.systems
        if system.system_number == position.system_number
        for brace_group in system.brace_groups
        if brace_group.first_staff_number <= position.staff_number <= brace_group.last_staff_number
    ]
    return brace_groups[0] if brace_groups else None
