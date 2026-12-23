"""Join the readings of a page's system bands into the reading of the whole page. Pure."""

from dataclasses import dataclass

from app.domain.sheet.system_bands import SystemBand
from app.llm.transcription.output_schema import BoundingBoxOutput, NoteOutput, RestOutput
from app.llm.transcription.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoicedStaffOutput,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class BandReading:
    """What was read on one band."""

    band: SystemBand
    output: VoicedPageOutput


def holds_one_system(output: VoicedPageOutput) -> bool:
    """Whether a band's reading is one system, as the band should show."""
    return {staff.system_number for staff in output.staves} <= {1}


def merged_page_output(readings: tuple[BandReading, ...]) -> VoicedPageOutput:
    """Number the systems from the top and place every box on the whole page.

    Title, composer and date are taken from the first band that has one. Every reading must
    hold one system (`holds_one_system`).
    """
    staves = tuple(
        _staff_on_page(staff=staff, band=reading.band, system_number=system_number)
        for system_number, reading in enumerate(readings, start=1)
        for staff in reading.output.staves
    )
    outputs = [reading.output for reading in readings]
    return VoicedPageOutput(
        title=next((output.title for output in outputs if output.title is not None), None),
        composer=next((output.composer for output in outputs if output.composer is not None), None),
        date_text=next(
            (output.date_text for output in outputs if output.date_text is not None), None
        ),
        staves=staves,
    )


def _staff_on_page(
    *, staff: VoicedStaffOutput, band: SystemBand, system_number: int
) -> VoicedStaffOutput:
    measures = tuple(_measure_on_page(measure=measure, band=band) for measure in staff.measures)
    return staff.model_copy(update={"system_number": system_number, "measures": measures})


def _measure_on_page(*, measure: VoicedMeasureOutput, band: SystemBand) -> VoicedMeasureOutput:
    voices = tuple(
        voice.model_copy(
            update={
                "events": tuple(_event_on_page(event=event, band=band) for event in voice.events)
            }
        )
        for voice in measure.voices
    )
    box = _box_on_page(box=measure.box, band=band)
    return measure.model_copy(update={"box": box, "voices": voices})


def _event_on_page(*, event: VoicedEventOutput, band: SystemBand) -> VoicedEventOutput:
    match event:
        case NoteOutput() | RestOutput():
            return event.model_copy(update={"box": _box_on_page(box=event.box, band=band)})
        case ChordOutput():
            notes = tuple(
                note.model_copy(update={"box": _box_on_page(box=note.box, band=band)})
                for note in event.notes
            )
            return event.model_copy(update={"notes": notes})


def _box_on_page(*, box: BoundingBoxOutput, band: SystemBand) -> BoundingBoxOutput:
    height = band.bottom - band.top
    return BoundingBoxOutput(
        x0=box.x0,
        y0=band.top + box.y0 * height,
        x1=box.x1,
        y1=min(band.top + box.y1 * height, 1.0),
    )
