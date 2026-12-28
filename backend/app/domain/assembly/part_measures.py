"""One measure of a part, built from the staves of a system that show it, or as a rest.

Pure domain code without I/O.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from app.domain.assembly.measure_columns import RestingMeasure, resting_page_measure
from app.domain.assembly.part_staff_voices import (
    PartStaff,
    direction_on_staff,
    part_spanner_ends_of_staff,
    part_voices_of_staff,
)
from app.domain.score.basics.element_id import ElementId, element_id_in_part
from app.domain.score.basics.provenance import Provenance, ProvenanceOrigin, bounding_box_around
from app.domain.score.basics.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.score.marks.closing_bar_line import combined_closing_bar_line
from app.domain.score.marks.directions import Direction
from app.domain.score.marks.jumps import combined_jump_marks
from app.domain.score.marks.repeats import combined_repeat_marks
from app.domain.score.model.measure import Voice
from app.domain.sheet.pages import PageMeasure, SpannerEnd

IMPLIED_REST_CONFIDENCE = 1.0
"""A left-out part rests for sure, so review has nothing to ask about it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _StaffMeasure:
    """One measure of a staff that the part is written on."""

    staff: PartStaff
    measure: PageMeasure


def left_out_measure(
    *, column: Sequence[PageMeasure], part_id: ElementId, voices_by_staff: Mapping[int, int]
) -> PageMeasure:
    """A rest where the system shows no staff of the part, boxed around the whole column.

    It takes over the signatures, repeat signs, bar line and jump marks of the column, which
    hold for the resting part too.
    """
    first_provenance = column[0].provenance
    provenance = Provenance(
        page_number=first_provenance.page_number,
        bounding_box=bounding_box_around([measure.provenance.bounding_box for measure in column]),
        confidence=IMPLIED_REST_CONFIDENCE,
        system_number=first_provenance.system_number,
        origin=ProvenanceOrigin.IMPLIED_BY_LAYOUT,
    )
    measure_id = element_id_in_part(element_id=column[0].element_id, part_id=part_id)
    resting_measure = RestingMeasure(
        element_id=measure_id,
        provenance=provenance,
        printed_time_signature=_first_time_signature(column),
        printed_key_signature=_first_key_signature(column),
        repeat_marks=combined_repeat_marks([measure.repeat_marks for measure in column]),
        closing_bar_line=combined_closing_bar_line(
            [measure.closing_bar_line for measure in column]
        ),
        jump_marks=combined_jump_marks([measure.jump_marks for measure in column]),
    )
    return resting_page_measure(resting_measure=resting_measure, voices_by_staff=voices_by_staff)


def _first_time_signature(measures: Sequence[PageMeasure]) -> TimeSignature | None:
    return next(
        (measure.printed_time_signature for measure in measures if measure.printed_time_signature),
        None,
    )


def _first_key_signature(measures: Sequence[PageMeasure]) -> KeySignature | None:
    return next(
        (measure.printed_key_signature for measure in measures if measure.printed_key_signature),
        None,
    )


def _empty_first_voice(part_staff: PartStaff) -> Voice:
    """Return the voice a measure gets when no staff of the part holds one."""
    first_voice = part_staff.voices[0]
    return Voice(
        voice_number=first_voice.voice_number_in_part,
        staff_number=first_voice.staff_number_in_part,
        events=(),
    )


def merged_measure(
    *, part_staves: Sequence[PartStaff], column_index: int, part_id: ElementId
) -> PageMeasure:
    """Put the part's voices and clefs of its staves into one measure."""
    staff_measures = [
        _StaffMeasure(staff=staff, measure=staff.measures[column_index]) for staff in part_staves
    ]
    measures = [staff_measure.measure for staff_measure in staff_measures]
    voices = _merged_voices(staff_measures=staff_measures, part_id=part_id)
    return PageMeasure(
        element_id=element_id_in_part(element_id=measures[0].element_id, part_id=part_id),
        printed_number=next(
            (measure.printed_number for measure in measures if measure.printed_number), None
        ),
        printed_time_signature=_first_time_signature(measures),
        printed_key_signature=_first_key_signature(measures),
        printed_clefs=_merged_clefs(staff_measures),
        voices=voices,
        directions=_merged_directions(staff_measures),
        spanner_ends=_merged_spanner_ends(staff_measures),
        repeat_marks=combined_repeat_marks([measure.repeat_marks for measure in measures]),
        closing_bar_line=combined_closing_bar_line(
            [measure.closing_bar_line for measure in measures]
        ),
        jump_marks=combined_jump_marks([measure.jump_marks for measure in measures]),
        provenance=_merged_provenance([measure.provenance for measure in measures]),
    )


def _merged_voices(
    *, staff_measures: Sequence[_StaffMeasure], part_id: ElementId
) -> tuple[Voice, ...]:
    voices: list[Voice] = []
    for staff_measure in staff_measures:
        voices.extend(
            part_voices_of_staff(
                staff=staff_measure.staff, measure=staff_measure.measure, part_id=part_id
            )
        )
    if not voices:
        voices.append(_empty_first_voice(staff_measures[0].staff))
    return tuple(voices)


def _merged_spanner_ends(staff_measures: Sequence[_StaffMeasure]) -> tuple[SpannerEnd, ...]:
    spanner_ends: list[SpannerEnd] = []
    for staff_measure in staff_measures:
        spanner_ends.extend(
            part_spanner_ends_of_staff(staff=staff_measure.staff, measure=staff_measure.measure)
        )
    return tuple(spanner_ends)


def _merged_clefs(staff_measures: Sequence[_StaffMeasure]) -> tuple[StaffClef, ...]:
    """The printed clefs, under the staff's number in the part."""
    clefs: list[StaffClef] = []
    for staff_measure in staff_measures:
        staff_number = staff_measure.staff.voices[0].staff_number_in_part
        clefs.extend(
            replace(clef, staff_number=staff_number) for clef in staff_measure.measure.printed_clefs
        )
    return tuple(clefs)


def _merged_directions(staff_measures: Sequence[_StaffMeasure]) -> tuple[Direction, ...]:
    """The directions, under the staff's number in the part."""
    directions: list[Direction] = []
    for staff_measure in staff_measures:
        staff_number = staff_measure.staff.voices[0].staff_number_in_part
        directions.extend(
            direction_on_staff(direction=direction, staff_number=staff_number)
            for direction in staff_measure.measure.directions
        )
    return tuple(directions)


def _merged_provenance(provenances: Sequence[Provenance]) -> Provenance:
    """One place for a measure on several staves; read if any of them was read."""
    if len(provenances) == 1:
        return provenances[0]
    origins = {provenance.origin for provenance in provenances}
    origin = ProvenanceOrigin.READ if ProvenanceOrigin.READ in origins else provenances[0].origin
    return replace(
        provenances[0],
        bounding_box=bounding_box_around([provenance.bounding_box for provenance in provenances]),
        confidence=min(provenance.confidence for provenance in provenances),
        origin=origin,
    )
