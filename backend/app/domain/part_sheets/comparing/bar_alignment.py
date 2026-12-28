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
            for text in _mark_texts(measure):
                marks.setdefault(text, index)
    return marks


def _mark_texts(measure: Measure) -> list[str]:
    """The measure's printed number and rehearsal marks, as they are compared."""
    texts: list[str] = []
    # The number comes first: of two marks on one bar, the first one listed anchors it.
    if measure.printed_number is not None:
        texts.append(f"measure {measure.printed_number}")
    texts.extend(
        f"mark {direction.text.strip().casefold()}"
        for direction in measure.directions
        if isinstance(direction, RehearsalMark)
    )
    return texts


@dataclass(frozen=True, slots=True, kw_only=True)
class _Anchor:
    """The bar of the score and the bar of the sheet that start at the same mark."""

    score_index: int
    sheet_index: int


def _anchors(marks: _Marks) -> tuple[_Anchor, ...]:
    """Measure index pairs that start at the same mark or number, in order in both."""
    anchors: list[_Anchor] = []
    for text, score_index in sorted(marks.score.items(), key=lambda mark: mark[1]):
        sheet_index = marks.sheet.get(text)
        if sheet_index is None:
            continue
        anchor = _Anchor(score_index=score_index, sheet_index=sheet_index)
        if not anchors or _is_later_in_both(anchor=anchor, earlier=anchors[-1]):
            anchors.append(anchor)
    return tuple(anchors)


def _is_later_in_both(*, anchor: _Anchor, earlier: _Anchor) -> bool:
    is_later_in_score = anchor.score_index > earlier.score_index
    return is_later_in_score and anchor.sheet_index > earlier.sheet_index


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


@dataclass(frozen=True, slots=True, kw_only=True)
class _Bars:
    """What the bars of the score's part and of the sheet say."""

    score: tuple[tuple[EventContent, ...], ...]
    sheet: tuple[tuple[EventContent, ...], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Section:
    """The bars between two marks both sides have; each end is not included."""

    score_start: int
    score_end: int
    sheet_start: int
    sheet_end: int


def _aligned_measures(*, problem: MeasureProblem, context: Context) -> tuple[AlignmentStep, ...]:
    """Align the bars, section by section between the marks both have."""
    bars = _Bars(
        score=tuple(
            score_contents(measure=measure, context=context) for measure in problem.part.measures
        ),
        sheet=tuple(
            sheet_contents(measure=measure, context=context)
            for measure in problem.sheet_part.measures
        ),
    )
    start_of_piece = _Anchor(score_index=0, sheet_index=0)
    end_of_piece = _Anchor(score_index=len(bars.score), sheet_index=len(bars.sheet))
    borders = [start_of_piece, *_anchors(problem.marks), end_of_piece]
    steps: list[AlignmentStep] = []
    for start, end in pairwise(borders):
        section = _Section(
            score_start=start.score_index,
            score_end=end.score_index,
            sheet_start=start.sheet_index,
            sheet_end=end.sheet_index,
        )
        steps.extend(_aligned_section(bars=bars, section=section))
    return tuple(steps)


def _aligned_section(*, bars: _Bars, section: _Section) -> list[AlignmentStep]:
    """Align one section; its steps count the bars from the start of the piece."""
    ends = _SectionEnds(
        is_start_of_piece=section.score_start == 0 and section.sheet_start == 0,
        is_end_of_piece=section.score_end == len(bars.score),
    )
    is_score_longer = len(bars.score) > len(bars.sheet)
    is_sheet_longer = len(bars.sheet) > len(bars.score)
    problem = AlignmentProblem(
        first=bars.score[section.score_start : section.score_end],
        second=bars.sheet[section.sheet_start : section.sheet_end],
        difference=share_of_differences,
        first_gaps=_surplus_gaps(is_longer=is_score_longer, section_ends=ends),
        second_gaps=_surplus_gaps(is_longer=is_sheet_longer, section_ends=ends),
    )
    return [_step_in_piece(step=step, section=section) for step in align_with_gaps(problem)]


def _step_in_piece(*, step: AlignmentStep, section: _Section) -> AlignmentStep:
    first_index, second_index = step.first_index, step.second_index
    return AlignmentStep(
        first_index=None if first_index is None else first_index + section.score_start,
        second_index=None if second_index is None else second_index + section.sheet_start,
    )


def score_contents(*, measure: Measure, context: Context) -> tuple[EventContent, ...]:
    """What the events of the compared voice of a score measure say."""
    voice = voice_of(measure=measure, context=context)
    return tuple(content_of_event(event=event, octave_shift=0) for event in voice.events)


def sheet_contents(*, measure: Measure, context: Context) -> tuple[EventContent, ...]:
    """What the events of a sheet measure say, in the octave of the score."""
    voice = voice_numbered(measure=measure, voice_number=FIRST_VOICE_NUMBER)
    shift = context.reading.octave_shift
    return tuple(content_of_event(event=event, octave_shift=shift) for event in voice.events)
