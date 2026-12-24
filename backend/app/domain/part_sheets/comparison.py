"""Compare a part sheet with its part of the score, bar by bar and note by note.

The bars of both are aligned first, so a bar one side lacks does not make every later bar
differ; rehearsal marks both have are fixed points. Inside a pair of bars the notes and rests
are aligned the same way. Both sides must be written in the same key; a part written an octave
away from the score is recognised and compared at the score's octave. Only one voice of the
sheet is compared, so the second voice of a divisi bar is not checked, and cue notes are not
told apart from the part's own notes.
"""

from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from itertools import pairwise, product
from typing import assert_never

from app.domain.part_sheets.disagreements import (
    DisagreementKind,
    SourceDisagreement,
)
from app.domain.part_sheets.event_content import (
    EventContent,
    content_of_event,
    event_alignment_problem,
    first_element_id,
    is_same_content,
    share_of_differences,
    shifted_by_octaves,
    single_reading,
)
from app.domain.part_sheets.gap_alignment import (
    GAP_COST,
    AlignmentProblem,
    AlignmentStep,
    GapCosts,
    align_with_gaps,
)
from app.domain.part_sheets.matching import (
    main_part_of_sheet,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.provenance import (
    Provenance,
    ProvenanceOrigin,
    bounding_box_around,
)
from app.domain.score.marks.directions import (
    RehearsalMark,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
    notes_of_event,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)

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
class _Context:
    """What stays the same over a whole comparison."""

    sheet_source_number: int
    reading: _Reading


@dataclass(frozen=True, slots=True, kw_only=True)
class _MeasurePair:
    score_measure: Measure
    sheet_measure: Measure


@dataclass(frozen=True, slots=True, kw_only=True)
class EventPair:
    """A note or rest of the score and the one of the sheet that stands opposite it."""

    score_event: Event
    sheet_event: Event


@dataclass(frozen=True, slots=True, kw_only=True)
class PairedBar:
    """A bar both have: its events on each side, and those that stand opposite each other."""

    measure_id: ElementId
    score_events: tuple[Event, ...]
    sheet_events: tuple[Event, ...]
    pairs: tuple[EventPair, ...]
    sheet_provenance: Provenance


@dataclass(frozen=True, slots=True, kw_only=True)
class _Alignment:
    """The aligned bars of a sheet and its part."""

    steps: tuple[AlignmentStep, ...]
    problem: "_MeasureProblem"
    context: _Context


def source_disagreements_from_scores(comparison: PartComparison) -> tuple[SourceDisagreement, ...]:
    """Every place where the sheet differs from its part, in the order of the score.

    A run of bars one side lacks is one difference, at its first bar.

    Args:
        comparison: The score, the confirmed part and what was read from the sheet.

    Returns:
        The differences; empty when the score no longer has the part.
    """
    alignment = _alignment_of(comparison)
    if alignment is None:
        return ()
    return tuple(
        _differences_of_steps(
            steps=alignment.steps, problem=alignment.problem, context=alignment.context
        )
    )


def paired_bars_from_scores(comparison: PartComparison) -> tuple[PairedBar, ...]:
    """Every bar both have, in the order of the score, with its events paired up.

    A sheet bar that was only padded says nothing and is left out.
    """
    alignment = _alignment_of(comparison)
    if alignment is None:
        return ()
    bars: list[PairedBar] = []
    for step in alignment.steps:
        if step.first_index is None or step.second_index is None:
            continue
        pair = _MeasurePair(
            score_measure=alignment.problem.part.measures[step.first_index],
            sheet_measure=alignment.problem.sheet_part.measures[step.second_index],
        )
        if pair.sheet_measure.provenance.origin is not ProvenanceOrigin.PADDED:
            bars.append(_paired_bar(pair=pair, context=alignment.context))
    return tuple(bars)


def _paired_bar(*, pair: _MeasurePair, context: _Context) -> PairedBar:
    score_events = _voice_of(measure=pair.score_measure, context=context).events
    sheet_events = _voice(measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER).events
    problem = event_alignment_problem(
        score_bar=_score_contents(measure=pair.score_measure, context=context),
        sheet_bar=_sheet_contents(measure=pair.sheet_measure, context=context),
    )
    pairs = tuple(
        EventPair(
            score_event=score_events[step.first_index], sheet_event=sheet_events[step.second_index]
        )
        for step in align_with_gaps(problem)
        if step.first_index is not None and step.second_index is not None
    )
    return PairedBar(
        measure_id=pair.score_measure.element_id,
        score_events=score_events,
        sheet_events=sheet_events,
        pairs=pairs,
        sheet_provenance=pair.sheet_measure.provenance,
    )


def _alignment_of(comparison: PartComparison) -> _Alignment | None:
    """Align the bars of the sheet with its part; None when the score no longer has it."""
    part = next(
        (part for part in comparison.score.parts if part.element_id == comparison.part_id), None
    )
    if part is None:
        return None
    sheet_part = main_part_of_sheet(comparison.sheet_score)
    context = _Context(
        sheet_source_number=comparison.sheet_source_number,
        reading=_reading_of_sheet(part=part, sheet_part=sheet_part),
    )
    marks = _Marks(
        score=_marks_of_parts(comparison.score.parts),
        sheet=_marks_of_parts(comparison.sheet_score.parts),
    )
    problem = _MeasureProblem(part=part, sheet_part=sheet_part, marks=marks)
    steps = _aligned_measures(problem=problem, context=context)
    return _Alignment(steps=steps, problem=problem, context=context)


def _differences_of_steps(
    *, steps: tuple[AlignmentStep, ...], problem: "_MeasureProblem", context: _Context
) -> list[SourceDisagreement]:
    disagreements: list[SourceDisagreement] = []
    previous_score_measure: Measure | None = None
    run_kind: DisagreementKind | None = None
    for step in steps:
        score_measure = (
            None if step.first_index is None else problem.part.measures[step.first_index]
        )
        sheet_measure = (
            None if step.second_index is None else problem.sheet_part.measures[step.second_index]
        )
        found: list[SourceDisagreement] = []
        if score_measure is not None and sheet_measure is not None:
            pair = _MeasurePair(score_measure=score_measure, sheet_measure=sheet_measure)
            found = _differences_in_measure(pair=pair, context=context)
        elif score_measure is not None:
            found = _bar_only_in_score(measure=score_measure, context=context)
        elif sheet_measure is not None:
            found = [
                _bar_only_in_sheet(
                    sheet_measure=sheet_measure,
                    neighbour=_Neighbour(
                        measure=previous_score_measure or problem.part.measures[0],
                        is_before_it=previous_score_measure is None,
                    ),
                    context=context,
                )
            ]
        is_one_sided = score_measure is None or sheet_measure is None
        # A rest bar only the score has says nothing, so it does not end a run either.
        if not is_one_sided or found:
            kind = found[0].kind if is_one_sided else None
            if kind is None or kind is not run_kind:
                disagreements.extend(found)
            run_kind = kind
        previous_score_measure = score_measure or previous_score_measure
    return disagreements


@dataclass(frozen=True, slots=True, kw_only=True)
class _Neighbour:
    """The score bar next to a bar only the sheet has."""

    measure: Measure
    is_before_it: bool
    """Whether the sheet's bar comes before this one: it is the score's first."""


def _bar_only_in_sheet(
    *, sheet_measure: Measure, neighbour: _Neighbour, context: _Context
) -> SourceDisagreement:
    """Placed after the score bar before it, or before the first bar when there is none."""
    place = neighbour.measure
    kind = (
        DisagreementKind.MEASURE_MISSING_AT_START
        if neighbour.is_before_it
        else DisagreementKind.MEASURE_MISSING_IN_SCORE
    )
    return SourceDisagreement(
        kind=kind,
        measure_id=place.element_id,
        voice_number=_voice_of(measure=place, context=context).voice_number,
        score_element_id=place.element_id,
        sheet_source_number=context.sheet_source_number,
        sheet_element_id=sheet_measure.element_id,
        sheet_provenance=sheet_measure.provenance,
    )


def _bar_only_in_score(*, measure: Measure, context: _Context) -> list[SourceDisagreement]:
    """A bar of rests only is not reported: parts sum those up, so it may just be unexpanded."""
    voice = _voice_of(measure=measure, context=context)
    if not any(notes_of_event(event) for event in voice.events):
        return []
    missing = SourceDisagreement(
        kind=DisagreementKind.MEASURE_MISSING_IN_SHEET,
        measure_id=measure.element_id,
        voice_number=voice.voice_number,
        score_element_id=measure.element_id,
        sheet_source_number=context.sheet_source_number,
    )
    return [missing]


def _voice(*, measure: Measure, voice_number: int) -> Voice:
    """The voice; a bar with one voice only is sung by every singer of the staff."""
    for voice in measure.voices:
        if voice.voice_number == voice_number:
            return voice
    return measure.voices[0]


def _voice_of(*, measure: Measure, context: _Context) -> Voice:
    """The voice of a score bar that the sheet is compared with."""
    return _voice(measure=measure, voice_number=context.reading.voice_number)


def _pitches(*, part: Part, voice_number: int) -> tuple[Pitch, ...]:
    return tuple(
        note.pitch
        for measure in part.measures
        for event in _voice(measure=measure, voice_number=voice_number).events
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
class _MeasureProblem:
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


def _aligned_measures(*, problem: _MeasureProblem, context: _Context) -> tuple[AlignmentStep, ...]:
    """Align the bars, section by section between the marks both have."""
    score_bars = tuple(
        _score_contents(measure=measure, context=context) for measure in problem.part.measures
    )
    sheet_bars = tuple(
        _sheet_contents(measure=measure, context=context) for measure in problem.sheet_part.measures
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


def _score_contents(*, measure: Measure, context: _Context) -> tuple[EventContent, ...]:
    voice = _voice_of(measure=measure, context=context)
    return tuple(content_of_event(event=event, octave_shift=0) for event in voice.events)


def _sheet_contents(*, measure: Measure, context: _Context) -> tuple[EventContent, ...]:
    voice = _voice(measure=measure, voice_number=FIRST_VOICE_NUMBER)
    shift = context.reading.octave_shift
    return tuple(content_of_event(event=event, octave_shift=shift) for event in voice.events)


def _differences_in_measure(*, pair: _MeasurePair, context: _Context) -> list[SourceDisagreement]:
    """Compare two bars note by note; a sheet bar that was only padded says nothing."""
    if pair.sheet_measure.provenance.origin is ProvenanceOrigin.PADDED:
        return []
    voice = _voice_of(measure=pair.score_measure, context=context)
    sheet_events = _voice(measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER).events
    score_bar = _score_contents(measure=pair.score_measure, context=context)
    sheet_bar = _sheet_contents(measure=pair.sheet_measure, context=context)
    base = SourceDisagreement(
        kind=DisagreementKind.DIFFERENT_EVENT,
        measure_id=pair.score_measure.element_id,
        voice_number=voice.voice_number,
        score_element_id=pair.score_measure.element_id,
        sheet_source_number=context.sheet_source_number,
        sheet_provenance=pair.sheet_measure.provenance,
    )
    differences: list[SourceDisagreement] = []
    previous_element_id: ElementId | None = None
    for step in align_with_gaps(event_alignment_problem(score_bar=score_bar, sheet_bar=sheet_bar)):
        if step.first_index is not None and step.second_index is not None:
            first, second = score_bar[step.first_index], sheet_bar[step.second_index]
            if not is_same_content(first=first, second=second):
                # A fix needs one note or rest on both sides; a chord gets none.
                is_single = len(first.readings) == 1 and len(second.readings) == 1
                differences.append(
                    replace(
                        base,
                        score_element_id=first_element_id(voice.events[step.first_index]),
                        sheet_element_id=first_element_id(sheet_events[step.second_index]),
                        sheet_provenance=_provenance_of(sheet_events[step.second_index]),
                        score_reading=first.readings[0] if is_single else None,
                        sheet_reading=second.readings[0] if is_single else None,
                    )
                )
        elif step.first_index is not None:
            differences.append(
                replace(
                    base,
                    kind=DisagreementKind.EVENT_MISSING_IN_SHEET,
                    score_element_id=first_element_id(voice.events[step.first_index]),
                    score_reading=single_reading(score_bar[step.first_index]),
                )
            )
        elif step.second_index is not None:
            # Several missed notes in a row share the previous element, in the sheet's order.
            differences.append(
                replace(
                    base,
                    kind=DisagreementKind.EVENT_MISSING_IN_SCORE,
                    previous_element_id=previous_element_id,
                    sheet_element_id=first_element_id(sheet_events[step.second_index]),
                    sheet_provenance=_provenance_of(sheet_events[step.second_index]),
                    sheet_reading=single_reading(sheet_bar[step.second_index]),
                )
            )
        if step.first_index is not None:
            previous_element_id = first_element_id(voice.events[step.first_index])
    return differences


def _provenance_of(event: Event) -> Provenance:
    """Where a note or rest was read; of a chord, where its first note was."""
    match event:
        case Note() | Rest():
            return event.provenance
        case Chord():
            box = bounding_box_around(tuple(note.provenance.bounding_box for note in event.notes))
            return replace(event.notes[0].provenance, bounding_box=box)
        case _:
            assert_never(event)
