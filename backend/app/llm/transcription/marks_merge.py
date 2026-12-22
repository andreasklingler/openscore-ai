"""Put the marks of the second call on the notes of the first, as one `MarkedPageOutput`.

A mark for a measure or voice that the notes do not have is dropped, so one misplaced mark never
loses a page. Pure, without I/O.
"""

from collections.abc import Sequence

from app.llm.transcription.marked_output_schema import (
    MarkedMeasureOutput,
    MarkedPageOutput,
    MarkedStaffOutput,
    MarkedVoiceOutput,
)
from app.llm.transcription.marks_output_schema import MarksMeasureOutput, MarksPageOutput
from app.llm.transcription.voiced_output_schema import (
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoicedStaffOutput,
)

type MeasurePlace = tuple[int, int, int]
"""System, staff and measure number, each from 1."""


def marked_output_of_notes_and_marks(
    *, notes: VoicedPageOutput, marks: MarksPageOutput
) -> MarkedPageOutput:
    """Combine a reading of the notes with the marks read for it."""
    marks_by_place: dict[MeasurePlace, list[MarksMeasureOutput]] = {}
    for measure in marks.measures:
        place = (measure.system_number, measure.staff_number, measure.measure_number)
        marks_by_place.setdefault(place, []).append(measure)
    staves = tuple(
        _marked_staff(staff=staff, marks_by_place=marks_by_place) for staff in notes.staves
    )
    return MarkedPageOutput.model_validate(
        {**notes.model_dump(exclude={"staves"}), "staves": staves}
    )


def _marked_staff(
    *,
    staff: VoicedStaffOutput,
    marks_by_place: dict[MeasurePlace, list[MarksMeasureOutput]],
) -> MarkedStaffOutput:
    measures = tuple(
        _marked_measure(
            measure=measure,
            marks=marks_by_place.get((staff.system_number, staff.staff_number, number), []),
        )
        for number, measure in enumerate(staff.measures, start=1)
    )
    return MarkedStaffOutput.model_validate(
        {**staff.model_dump(exclude={"measures"}), "measures": measures}
    )


def _marked_measure(
    *, measure: VoicedMeasureOutput, marks: Sequence[MarksMeasureOutput]
) -> MarkedMeasureOutput:
    voices = tuple(
        MarkedVoiceOutput.model_validate(
            {
                **voice.model_dump(),
                "marks": tuple(
                    mark
                    for measure_marks in marks
                    for marked_voice in measure_marks.voices
                    if marked_voice.voice_number == voice.voice_number
                    for mark in marked_voice.marks
                ),
            }
        )
        for voice in measure.voices
    )
    directions = tuple(
        direction for measure_marks in marks for direction in measure_marks.directions
    )
    return MarkedMeasureOutput.model_validate(
        {**measure.model_dump(exclude={"voices"}), "voices": voices, "directions": directions}
    )
