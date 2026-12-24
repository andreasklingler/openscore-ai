"""Put the marks of the second call on the notes of the first, as one `MarkedPageOutput`.

A mark for a measure or voice that the notes do not have is dropped, so one misplaced mark never
loses a page. Repeat signs, endings, bar lines and jump signs hold for all staves of their system,
so one read at any staff is put on each of them. Pure, without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.marks.closing_bar_line import (
    combined_closing_bar_line,
)
from app.domain.score.marks.jumps import (
    combined_jump_marks,
)
from app.llm.transcription.conversion.marked_page_conversion import (
    jump_marks_of_signs,
)
from app.llm.transcription.marks.marks_output_schema import (
    MarksMeasureOutput,
    MarksPageOutput,
)
from app.llm.transcription.schemas.marked_output_schema import (
    NO_REPEAT_OUTPUT,
    NO_SIGNS_OUTPUT,
    MarkedMeasureOutput,
    MarkedPageOutput,
    MarkedStaffOutput,
    MarkedVoiceOutput,
    RepeatOutput,
    SignsOutput,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoicedStaffOutput,
)

type MeasurePlace = tuple[int, int, int]
"""System, staff and measure number, each from 1."""

type SystemMeasure = tuple[int, int]
"""System and measure number, each from 1."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _MeasureBarSigns:
    """What one measure of a system says at its bar lines, on every staff alike."""

    repeat: RepeatOutput
    signs: SignsOutput


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarSigns:
    """The bar line signs of every measure of the page that has any."""

    repeats: dict[SystemMeasure, RepeatOutput]
    signs: dict[SystemMeasure, SignsOutput]


def marked_output_of_notes_and_marks(
    *, notes: VoicedPageOutput, marks: MarksPageOutput
) -> MarkedPageOutput:
    """Combine a reading of the notes with the marks read for it."""
    marks_by_place: dict[MeasurePlace, list[MarksMeasureOutput]] = {}
    for measure in marks.measures:
        place = (measure.system_number, measure.staff_number, measure.measure_number)
        marks_by_place.setdefault(place, []).append(measure)
    bar_signs = _BarSigns(
        repeats=_repeats_of_system_measures(marks), signs=_signs_of_system_measures(marks)
    )
    staves = tuple(
        _marked_staff(staff=staff, marks_by_place=marks_by_place, bar_signs=bar_signs)
        for staff in notes.staves
    )
    return MarkedPageOutput.model_validate(
        {**notes.model_dump(exclude={"staves"}), "staves": staves}
    )


def _repeats_of_system_measures(marks: MarksPageOutput) -> dict[SystemMeasure, RepeatOutput]:
    repeats: dict[SystemMeasure, RepeatOutput] = {}
    for measure in marks.measures:
        place = (measure.system_number, measure.measure_number)
        known = repeats.get(place, NO_REPEAT_OUTPUT)
        repeats[place] = RepeatOutput(
            starts_repeat=known.starts_repeat or measure.repeat.starts_repeat,
            ends_repeat=known.ends_repeat or measure.repeat.ends_repeat,
            ending_numbers=tuple(sorted({*known.ending_numbers, *measure.repeat.ending_numbers})),
        )
    return repeats


def _signs_of_system_measures(marks: MarksPageOutput) -> dict[SystemMeasure, SignsOutput]:
    signs: dict[SystemMeasure, SignsOutput] = {}
    for measure in marks.measures:
        place = (measure.system_number, measure.measure_number)
        known = signs.get(place, NO_SIGNS_OUTPUT)
        signs[place] = _combined_signs(known=known, read=measure.signs)
    return signs


def _combined_signs(*, known: SignsOutput, read: SignsOutput) -> SignsOutput:
    """A sign either of them has counts, as the score model combines parts."""
    jumps = combined_jump_marks([jump_marks_of_signs(known), jump_marks_of_signs(read)])
    return SignsOutput(
        closing_bar_line=combined_closing_bar_line([known.closing_bar_line, read.closing_bar_line]),
        has_segno=jumps.has_segno,
        starts_coda=jumps.starts_coda,
        leaves_for_coda=jumps.leaves_for_coda,
        ends_at_fine=jumps.ends_at_fine,
        jump=jumps.jump,
    )


def _marked_staff(
    *,
    staff: VoicedStaffOutput,
    marks_by_place: dict[MeasurePlace, list[MarksMeasureOutput]],
    bar_signs: _BarSigns,
) -> MarkedStaffOutput:
    measures = tuple(
        _marked_measure(
            measure=measure,
            marks=marks_by_place.get((staff.system_number, staff.staff_number, number), []),
            bar_signs=_MeasureBarSigns(
                repeat=bar_signs.repeats.get((staff.system_number, number), NO_REPEAT_OUTPUT),
                signs=bar_signs.signs.get((staff.system_number, number), NO_SIGNS_OUTPUT),
            ),
        )
        for number, measure in enumerate(staff.measures, start=1)
    )
    return MarkedStaffOutput.model_validate(
        {**staff.model_dump(exclude={"measures"}), "measures": measures}
    )


def _marked_measure(
    *,
    measure: VoicedMeasureOutput,
    marks: Sequence[MarksMeasureOutput],
    bar_signs: _MeasureBarSigns,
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
                "tuplets": tuple(
                    tuplet
                    for measure_marks in marks
                    for marked_voice in measure_marks.voices
                    if marked_voice.voice_number == voice.voice_number
                    for tuplet in marked_voice.tuplets
                ),
            }
        )
        for voice in measure.voices
    )
    directions = tuple(
        direction for measure_marks in marks for direction in measure_marks.directions
    )
    return MarkedMeasureOutput.model_validate(
        {
            **measure.model_dump(exclude={"voices"}),
            "voices": voices,
            "directions": directions,
            "repeat": bar_signs.repeat,
            "signs": bar_signs.signs,
        }
    )
