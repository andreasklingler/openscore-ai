"""Line up the bars of a part sheet with the bars of its part of the score."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import pairwise, product

from app.domain.part_sheets.comparing.event_content import (
    EventContent,
    content_of_event,
    share_of_differences,
    shifted_by_octaves,
)
from app.domain.part_sheets.comparing.gap_alignment import (
    GAP_COST,
    AlignmentProblem,
    AlignmentStep,
    GapCosts,
    align_with_gaps,
)
from app.domain.part_sheets.comparing.matching import main_part_of_sheet
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.marks.directions import RehearsalMark
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.measure import FIRST_VOICE_NUMBER, Measure, Voice
from app.domain.score.model.score import Part, Score

SURPLUS_BAR_COST = 0.9
"""The cost of a bar the longer side has before or after the other one, against 1 elsewhere.

A part sheet and the score often do not cover the same stretch: the score may go on into the
next movement, or the sheet may hold movements the score does not.
"""

OCTAVE_SHIFTS = (0, -1, 1)
"""Octaves the sheet may be written away from the score; on a tie the first wins."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PartComparison:
    """What to compare: the score, the part the sheet was confirmed as, and the sheet."""

    score: Score
    part_id: ElementId
    sheet_score: Score
    sheet_source_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Reading:
    """Which voice of the part the sheet is, and how many octaves it is written away."""

    voice_number: int
    octave_shift: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """What stays the same over a whole comparison."""

    sheet_source_number: int
    reading: _Reading


@dataclass(frozen=True, slots=True, kw_only=True)
class _Alignment:
    """The aligned bars of a sheet and its part."""

    steps: tuple[AlignmentStep, ...]
    problem: "MeasureProblem"
    context: Context


def alignment_of(comparison: PartComparison) -> _Alignment | None:
    """Align the bars of the sheet with its part; None when the score no longer has it."""
    part = next(
        (part for part in comparison.score.parts if part.element_id == comparison.part_id), None
    )
    if part is None:
        return None
    sheet_part = main_part_of_sheet(comparison.sheet_score)
    context = Context(
        sheet_source_number=comparison.sheet_source_number,
        reading=_reading_of_sheet(part=part, sheet_part=sheet_part),
    )
    marks = _Marks(
        score=_marks_of_parts(comparison.score.parts),
        sheet=_marks_of_parts(comparison.sheet_score.parts),
    )
    problem = MeasureProblem(part=part, sheet_part=sheet_part, marks=marks)
    steps = _aligned_measures(problem=problem, context=context)
    return _Alignment(steps=steps, problem=problem, context=context)


def voice_numbered(*, measure: Measure, voice_number: int) -> Voice:
    """The voice; a bar with one voice only is sung by every singer of the staff."""
    for voice in measure.voices:
        if voice.voice_number == voice_number:
            return voice
    return measure.voices[0]


def voice_of(*, measure: Measure, context: Context) -> Voice:
    """The voice of a score bar that the sheet is compared with."""
    return voice_numbered(measure=measure, voice_number=context.reading.voice_number)


def _pitches(*, part: Part, voice_number: int) -> tuple[Pitch, ...]:
    return tuple(
        note.pitch
        for measure in part.measures
        for event in voice_numbered(measure=measure, voice_number=voice_number).events
        for note in notes_of_event(event)
    )


def _count_of_common_pitches(*, first: tuple[Pitch, ...], second: tuple[Pitch, ...]) -> int:
    matcher = SequenceMatcher(a=first, b=second, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())


def _reading_of_sheet(*, part: Part, sheet_part: Part) -> _Reading:
    """The voice and octave shift under which most notes of the sheet agree with the part.

    Ties prefer no shift, then the first voice.
    """
    voice_numbers = sorted(
        {voice.voice_number for measure in part.measures for voice in measure.voices}
    )
    sheet_pitches = _pitches(part=sheet_part, voice_number=FIRST_VOICE_NUMBER)

    def common_count(reading: _Reading) -> int:
        shifted = tuple(
            shifted_by_octaves(pitch=pitch, octaves=reading.octave_shift) for pitch in sheet_pitches
        )
        score_pitches = _pitches(part=part, voice_number=reading.voice_number)
        return _count_of_common_pitches(first=score_pitches, second=shifted)

    readings = [
        _Reading(voice_number=voice_number, octave_shift=shift)
        for shift, voice_number in product(OCTAVE_SHIFTS, voice_numbers)
    ]
    return max(readings, key=common_count)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Marks:
    """The measure index of each rehearsal mark and printed number, in score and sheet."""

    score: dict[str, int]
    sheet: dict[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureProblem:
    """The two parts whose bars are lined up, and the marks of each."""

    part: Part
    sheet_part: Part
    marks: _Marks


def _marks_of_parts(parts: tuple[Part, ...]) -> dict[str, int]:
    """Where each rehearsal mark and printed measure number is.

    All parts are looked at: a mark is often written above one staff only, and measure
    indexes are the same in every part.
    """
    marks: dict[str, int] = {}
    for part in parts:
        for index, measure in enumerate(part.measures):
            if measure.printed_number is not None:
                marks.setdefault(f"measure {measure.printed_number}", index)
            for direction in measure.directions:
                if isinstance(direction, RehearsalMark):
                    marks.setdefault(f"mark {direction.text.strip().casefold()}", index)
    return marks


def _anchors(marks: _Marks) -> tuple[tuple[int, int], ...]:
    """Measure index pairs that start at the same mark or number, in order in both."""
    anchors: list[tuple[int, int]] = []
    for text, score_index in sorted(marks.score.items(), key=lambda mark: mark[1]):
        sheet_index = marks.sheet.get(text)
        is_after_the_last = not anchors or (
            sheet_index is not None
            and score_index > anchors[-1][0]
            and sheet_index > anchors[-1][1]
        )
        if sheet_index is not None and is_after_the_last:
            anchors.append((score_index, sheet_index))
    return tuple(anchors)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SectionEnds:
    """Whether a section between two marks starts or ends the piece."""

    is_start_of_piece: bool
    is_end_of_piece: bool


def _surplus_gaps(*, is_longer: bool, section_ends: _SectionEnds) -> GapCosts:
    """Cheap gaps at the piece's ends for the side that has more bars, and only for that one.

    Cheap gaps for both sides would make leaving bars unpaired cheaper than comparing them.
    """
    return GapCosts(
        leading=SURPLUS_BAR_COST if is_longer and section_ends.is_start_of_piece else GAP_COST,
        trailing=SURPLUS_BAR_COST if is_longer and section_ends.is_end_of_piece else GAP_COST,
    )


def _aligned_measures(*, problem: MeasureProblem, context: Context) -> tuple[AlignmentStep, ...]:
    """Align the bars, section by section between the marks both have."""
    score_bars = tuple(
        score_contents(measure=measure, context=context) for measure in problem.part.measures
    )
    sheet_bars = tuple(
        sheet_contents(measure=measure, context=context) for measure in problem.sheet_part.measures
    )
    borders = [(0, 0), *_anchors(problem.marks), (len(score_bars), len(sheet_bars))]
    steps: list[AlignmentStep] = []
    is_score_longer = len(score_bars) > len(sheet_bars)
    is_sheet_longer = len(sheet_bars) > len(score_bars)
    for (score_start, sheet_start), (score_end, sheet_end) in pairwise(borders):
        ends = _SectionEnds(
            is_start_of_piece=score_start == 0 and sheet_start == 0,
            is_end_of_piece=score_end == len(score_bars),
        )
        section = AlignmentProblem(
            first=score_bars[score_start:score_end],
            second=sheet_bars[sheet_start:sheet_end],
            difference=share_of_differences,
            first_gaps=_surplus_gaps(is_longer=is_score_longer, section_ends=ends),
            second_gaps=_surplus_gaps(is_longer=is_sheet_longer, section_ends=ends),
        )
        steps.extend(
            AlignmentStep(
                first_index=None if step.first_index is None else step.first_index + score_start,
                second_index=None if step.second_index is None else step.second_index + sheet_start,
            )
            for step in align_with_gaps(section)
        )
    return tuple(steps)


def score_contents(*, measure: Measure, context: Context) -> tuple[EventContent, ...]:
    """What the events of the compared voice of a score measure say."""
    voice = voice_of(measure=measure, context=context)
    return tuple(content_of_event(event=event, octave_shift=0) for event in voice.events)


def sheet_contents(*, measure: Measure, context: Context) -> tuple[EventContent, ...]:
    """What the events of a sheet measure say, in the octave of the score."""
    voice = voice_numbered(measure=measure, voice_number=FIRST_VOICE_NUMBER)
    shift = context.reading.octave_shift
    return tuple(content_of_event(event=event, octave_shift=shift) for event in voice.events)
