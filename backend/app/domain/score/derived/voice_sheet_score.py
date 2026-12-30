"""The score of one voice sheet: the chosen parts, with the signs that concern everyone.

A full score writes repeat signs, rehearsal letters and tempo words once, mostly above the top
part. A player who only sees their own part needs them too.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, TimeSignature
from app.domain.score.derived.tempo_words import is_tempo_text
from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.directions import Direction, RehearsalMark, WordsMark
from app.domain.score.marks.jumps import JumpMarks
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score, part_with_measures
from app.domain.score.views.playback_order import jump_marks_of_parts, repeat_marks_of_parts


@dataclass(frozen=True, slots=True, kw_only=True)
class _SharedSigns:
    """What every player needs to know about one bar."""

    repeat_marks: RepeatMarks
    jump_marks: JumpMarks
    time_signature: TimeSignature | None
    closing_bar_line: ClosingBarLine | None
    rehearsal_marks: tuple[RehearsalMark, ...]
    tempo_words: tuple[WordsMark, ...]


def voice_sheet_score(*, score: Score, part_ids: Sequence[ElementId]) -> Score:
    """A voice sheet holds the chosen parts and every sign that concerns all players.

    Args:
        score: The whole piece.
        part_ids: The parts on this sheet, all of them in the score.

    Returns:
        A score of only these parts, in the order of the full score.
    """
    shared_signs = _shared_signs_of_bars(score)
    chosen_parts = [part for part in score.parts if part.element_id in part_ids]
    sheet_parts = [
        _part_with_shared_signs(part=part, shared_signs=shared_signs) for part in chosen_parts
    ]
    # Letters and words are written once per sheet, above its top part.
    sheet_parts[0] = _part_with_shared_words(part=sheet_parts[0], shared_signs=shared_signs)
    return replace(
        score,
        parts=tuple(
            _part_with_partner_on_sheet(part=part, part_ids=part_ids) for part in sheet_parts
        ),
    )


def _part_with_partner_on_sheet(*, part: Part, part_ids: Sequence[ElementId]) -> Part:
    """A part names the part that shares its staff only if both are on the sheet."""
    is_partner_on_sheet = part.shares_staff_with in part_ids
    if is_partner_on_sheet:
        return part
    return replace(part, shares_staff_with=None)


def _shared_signs_of_bars(score: Score) -> tuple[_SharedSigns, ...]:
    """The shared signs of each measure index."""
    repeat_marks = repeat_marks_of_parts(score.parts)
    jump_marks = jump_marks_of_parts(score.parts)
    shared_signs: list[_SharedSigns] = []
    measures_by_index = zip(*(part.measures for part in score.parts), strict=True)
    for index, measures in enumerate(measures_by_index):
        shared_signs.append(
            _SharedSigns(
                repeat_marks=repeat_marks[index],
                jump_marks=jump_marks[index],
                time_signature=_first_time_signature(measures),
                closing_bar_line=_first_closing_bar_line(measures),
                rehearsal_marks=_rehearsal_marks(measures),
                # Tempo words stand above the top part of a score.
                tempo_words=_tempo_words(measures[0]),
            )
        )
    return tuple(shared_signs)


def _first_time_signature(measures: Sequence[Measure]) -> TimeSignature | None:
    printed = (measure.printed_time_signature for measure in measures)
    return next((signature for signature in printed if signature is not None), None)


def _first_closing_bar_line(measures: Sequence[Measure]) -> ClosingBarLine | None:
    bar_lines = (measure.closing_bar_line for measure in measures)
    return next((bar_line for bar_line in bar_lines if bar_line is not None), None)


def _rehearsal_marks(measures: Sequence[Measure]) -> tuple[RehearsalMark, ...]:
    """Each rehearsal letter of the bar once, whichever parts have it."""
    marks_by_text: dict[str, RehearsalMark] = {}
    for measure in measures:
        for direction in measure.directions:
            if isinstance(direction, RehearsalMark):
                marks_by_text.setdefault(direction.text, direction)
    return tuple(marks_by_text.values())


def _tempo_words(measure: Measure) -> tuple[WordsMark, ...]:
    """The words of a bar that set the speed; "dolce" or "solo" stay with their own part."""
    return tuple(
        direction
        for direction in measure.directions
        if isinstance(direction, WordsMark) and is_tempo_text(direction.text)
    )


def _part_with_shared_signs(*, part: Part, shared_signs: tuple[_SharedSigns, ...]) -> Part:
    measures = tuple(
        _measure_with_shared_signs(measure=measure, shared_signs=signs)
        for measure, signs in zip(part.measures, shared_signs, strict=True)
    )
    return part_with_measures(part=part, measures=measures)


def _part_with_shared_words(*, part: Part, shared_signs: tuple[_SharedSigns, ...]) -> Part:
    measures = tuple(
        replace(measure, directions=_directions_with_shared_words(measure=measure, signs=signs))
        for measure, signs in zip(part.measures, shared_signs, strict=True)
    )
    return part_with_measures(part=part, measures=measures)


def _measure_with_shared_signs(*, measure: Measure, shared_signs: _SharedSigns) -> Measure:
    """The part's own time signature and bar line win over another part's."""
    return replace(
        measure,
        repeat_marks=shared_signs.repeat_marks,
        jump_marks=shared_signs.jump_marks,
        printed_time_signature=measure.printed_time_signature or shared_signs.time_signature,
        closing_bar_line=measure.closing_bar_line or shared_signs.closing_bar_line,
    )


def _directions_with_shared_words(
    *, measure: Measure, signs: _SharedSigns
) -> tuple[Direction, ...]:
    """Add the rehearsal letters and tempo words that the bar does not have yet."""
    own_texts = {
        direction.text
        for direction in measure.directions
        if isinstance(direction, WordsMark | RehearsalMark)
    }
    added: list[Direction] = []
    for mark in (*signs.rehearsal_marks, *signs.tempo_words):
        if mark.text in own_texts:
            continue
        place = replace(mark.place, staff_number=FIRST_STAFF_NUMBER)
        added.append(replace(mark, place=place))
    return (*measure.directions, *added)
