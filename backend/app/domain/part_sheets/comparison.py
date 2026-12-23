"""Compare a part sheet with its part of the score, bar by bar and note by note.

The bars of both are aligned first, so a bar one side lacks does not make every later bar
differ; rehearsal marks both have are fixed points. Inside a pair of bars the notes and rests
are aligned the same way. Both sides must be written in the same key; a part written an octave
away from the score is recognised and compared at the score's octave.
"""

from dataclasses import dataclass, replace
from itertools import pairwise

from app.domain.part_sheets.disagreements import DisagreementKind, SourceDisagreement
from app.domain.part_sheets.gap_alignment import AlignmentProblem, AlignmentStep, align_with_gaps
from app.domain.part_sheets.matching import main_part_of_sheet
from app.domain.score.directions import RehearsalMark
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Event, Note, Rest, notes_of_event
from app.domain.score.measure import FIRST_VOICE_NUMBER, Measure
from app.domain.score.pitch import Pitch
from app.domain.score.provenance import EventReading, NoteReading, RestReading
from app.domain.score.score import Part, Score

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
class _Content:
    """What an event says, without id and place: what two sources are compared by."""

    readings: tuple[EventReading, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _MeasurePair:
    score_measure: Measure
    sheet_measure: Measure
    voice_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Context:
    """What stays the same over a whole comparison."""

    sheet_source_number: int
    voice_number: int
    octave_shift: int


def source_disagreements_from_scores(comparison: PartComparison) -> tuple[SourceDisagreement, ...]:
    """Every place where the sheet differs from its part, in the order of the score.

    Args:
        comparison: The score, the confirmed part and what was read from the sheet.

    Returns:
        The differences; empty when the score no longer has the part.
    """
    part = next((p for p in comparison.score.parts if p.element_id == comparison.part_id), None)
    if part is None:
        return ()
    sheet_part = main_part_of_sheet(comparison.sheet_score)
    context = _Context(
        sheet_source_number=comparison.sheet_source_number,
        voice_number=_voice_the_sheet_is(part=part, sheet_part=sheet_part),
        octave_shift=_octave_shift(part=part, sheet_part=sheet_part),
    )
    steps = _aligned_measures(part=part, sheet_part=sheet_part, context=context)
    disagreements: list[SourceDisagreement] = []
    previous_score_measure = part.measures[0]
    for step in steps:
        score_measure = None if step.first_index is None else part.measures[step.first_index]
        sheet_measure = (
            None if step.second_index is None else sheet_part.measures[step.second_index]
        )
        if score_measure is not None and sheet_measure is not None:
            pair = _MeasurePair(
                score_measure=score_measure,
                sheet_measure=sheet_measure,
                voice_number=context.voice_number,
            )
            disagreements.extend(_differences_in_measure(pair=pair, context=context))
        elif score_measure is not None:
            disagreements.extend(_bar_only_in_score(measure=score_measure, context=context))
        elif sheet_measure is not None:
            disagreements.append(
                SourceDisagreement(
                    kind=DisagreementKind.MEASURE_MISSING_IN_SCORE,
                    measure_id=previous_score_measure.element_id,
                    voice_number=context.voice_number,
                    score_element_id=previous_score_measure.element_id,
                    sheet_source_number=context.sheet_source_number,
                    sheet_element_id=sheet_measure.element_id,
                )
            )
        previous_score_measure = score_measure or previous_score_measure
    return tuple(disagreements)


def _bar_only_in_score(*, measure: Measure, context: _Context) -> tuple[SourceDisagreement, ...]:
    """A bar of rests only is not reported: parts sum those up, so it may just be unexpanded."""
    events = _events_of_voice(measure=measure, voice_number=context.voice_number)
    if not any(notes_of_event(event) for event in events):
        return ()
    missing = SourceDisagreement(
        kind=DisagreementKind.MEASURE_MISSING_IN_SHEET,
        measure_id=measure.element_id,
        voice_number=context.voice_number,
        score_element_id=measure.element_id,
        sheet_source_number=context.sheet_source_number,
    )
    return (missing,)


def _events_of_voice(*, measure: Measure, voice_number: int) -> tuple[Event, ...]:
    """The events of the voice; a bar with one voice only is sung by every singer of it."""
    for voice in measure.voices:
        if voice.voice_number == voice_number:
            return voice.events
    return measure.voices[0].events


def _pitches(*, part: Part, voice_number: int) -> tuple[Pitch, ...]:
    return tuple(
        note.pitch
        for measure in part.measures
        for event in _events_of_voice(measure=measure, voice_number=voice_number)
        for note in notes_of_event(event)
    )


def _count_of_common_pitches(*, first: tuple[Pitch, ...], second: tuple[Pitch, ...]) -> int:
    steps = align_with_gaps(
        AlignmentProblem(first=first, second=second, difference=lambda a, b: float(a != b))
    )
    return sum(
        1
        for step in steps
        if step.first_index is not None
        and step.second_index is not None
        and first[step.first_index] == second[step.second_index]
    )


def _voice_the_sheet_is(*, part: Part, sheet_part: Part) -> int:
    """For a shared staff: the voice of the part whose notes agree best with the sheet."""
    voice_numbers = sorted(
        {voice.voice_number for measure in part.measures for voice in measure.voices}
    )
    if len(voice_numbers) == 1:
        return voice_numbers[0]
    sheet_pitches = _pitches(part=sheet_part, voice_number=FIRST_VOICE_NUMBER)
    return max(
        voice_numbers,
        key=lambda number: _count_of_common_pitches(
            first=_pitches(part=part, voice_number=number), second=sheet_pitches
        ),
    )


def _octave_shift(*, part: Part, sheet_part: Part) -> int:
    """The octaves to add to the sheet's notes to compare them with the score's."""
    score_pitches = _pitches(part=part, voice_number=FIRST_VOICE_NUMBER)
    sheet_pitches = _pitches(part=sheet_part, voice_number=FIRST_VOICE_NUMBER)
    return max(
        OCTAVE_SHIFTS,
        key=lambda shift: _count_of_common_pitches(
            first=score_pitches,
            second=tuple(_shifted(pitch=pitch, octaves=shift) for pitch in sheet_pitches),
        ),
    )


def _shifted(*, pitch: Pitch, octaves: int) -> Pitch:
    octave = min(max(pitch.octave + octaves, 0), 9)
    return replace(pitch, octave=octave)


def _rehearsal_marks(part: Part) -> dict[str, int]:
    """The index of the measure of each rehearsal mark."""
    return {
        direction.text.strip().casefold(): index
        for index, measure in enumerate(part.measures)
        for direction in measure.directions
        if isinstance(direction, RehearsalMark)
    }


def _anchors(*, part: Part, sheet_part: Part) -> tuple[tuple[int, int], ...]:
    """Measure index pairs that start at the same rehearsal mark, in order in both."""
    sheet_marks = _rehearsal_marks(sheet_part)
    anchors: list[tuple[int, int]] = []
    for text, score_index in sorted(_rehearsal_marks(part).items(), key=lambda mark: mark[1]):
        sheet_index = sheet_marks.get(text)
        if sheet_index is not None and (not anchors or sheet_index > anchors[-1][1]):
            anchors.append((score_index, sheet_index))
    return tuple(anchors)


def _aligned_measures(
    *, part: Part, sheet_part: Part, context: _Context
) -> tuple[AlignmentStep, ...]:
    """Align the bars, section by section between the rehearsal marks."""

    def difference(first: Measure, second: Measure) -> float:
        pair = _MeasurePair(
            score_measure=first, sheet_measure=second, voice_number=context.voice_number
        )
        return _share_of_differences(pair=pair, context=context)

    borders = [
        (0, 0),
        *_anchors(part=part, sheet_part=sheet_part),
        (len(part.measures), len(sheet_part.measures)),
    ]
    steps: list[AlignmentStep] = []
    for (score_start, sheet_start), (score_end, sheet_end) in pairwise(borders):
        section = AlignmentProblem(
            first=part.measures[score_start:score_end],
            second=sheet_part.measures[sheet_start:sheet_end],
            difference=difference,
        )
        steps.extend(
            AlignmentStep(
                first_index=None if step.first_index is None else step.first_index + score_start,
                second_index=None if step.second_index is None else step.second_index + sheet_start,
            )
            for step in align_with_gaps(section)
        )
    return tuple(steps)


def _content(*, event: Event, octave_shift: int) -> _Content:
    match event:
        case Rest():
            # A full-measure rest lasts the bar, whatever its written duration.
            duration = event.duration
            return _Content(
                readings=(RestReading(duration=duration, is_full_measure=event.is_full_measure),)
            )
        case Note() | Chord():
            return _Content(
                readings=tuple(
                    NoteReading(
                        pitch=_shifted(pitch=note.pitch, octaves=octave_shift),
                        duration=note.duration,
                        tied_to_next=note.tied_to_next,
                    )
                    for note in notes_of_event(event)
                )
            )


def _is_same(*, first: _Content, second: _Content) -> bool:
    if first == second:
        return True
    return all(
        isinstance(reading, RestReading) and reading.is_full_measure
        for reading in (*first.readings, *second.readings)
    )


def _contents(*, pair: _MeasurePair, context: _Context) -> AlignmentProblem[_Content]:
    score_events = _events_of_voice(measure=pair.score_measure, voice_number=pair.voice_number)
    sheet_events = _events_of_voice(measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER)
    return AlignmentProblem(
        first=tuple(_content(event=event, octave_shift=0) for event in score_events),
        second=tuple(
            _content(event=event, octave_shift=context.octave_shift) for event in sheet_events
        ),
        difference=lambda first, second: float(not _is_same(first=first, second=second)),
    )


def _share_of_differences(*, pair: _MeasurePair, context: _Context) -> float:
    """How unlike two bars are: 0 when equal, 1 when nothing agrees."""
    problem = _contents(pair=pair, context=context)
    longest = max(len(problem.first), len(problem.second))
    if longest == 0:
        return 0.0
    steps = align_with_gaps(problem)
    equal = sum(
        1
        for step in steps
        if step.first_index is not None
        and step.second_index is not None
        and _is_same(
            first=problem.first[step.first_index], second=problem.second[step.second_index]
        )
    )
    return 1.0 - equal / longest


def _differences_in_measure(*, pair: _MeasurePair, context: _Context) -> list[SourceDisagreement]:
    score_events = _events_of_voice(measure=pair.score_measure, voice_number=pair.voice_number)
    sheet_events = _events_of_voice(measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER)
    problem = _contents(pair=pair, context=context)
    base = SourceDisagreement(
        kind=DisagreementKind.DIFFERENT_EVENT,
        measure_id=pair.score_measure.element_id,
        voice_number=pair.voice_number,
        score_element_id=pair.score_measure.element_id,
        sheet_source_number=context.sheet_source_number,
    )
    differences: list[SourceDisagreement] = []
    previous_element_id: ElementId | None = None
    for step in align_with_gaps(problem):
        score_event = None if step.first_index is None else score_events[step.first_index]
        sheet_event = None if step.second_index is None else sheet_events[step.second_index]
        if step.first_index is not None and step.second_index is not None:
            first, second = problem.first[step.first_index], problem.second[step.second_index]
            if not _is_same(first=first, second=second):
                differences.append(
                    replace(
                        base,
                        score_element_id=_first_element_id(score_events[step.first_index]),
                        sheet_element_id=_first_element_id(sheet_events[step.second_index]),
                        score_reading=_single_reading(first),
                        sheet_reading=_single_reading(second),
                    )
                )
        elif score_event is not None and step.first_index is not None:
            differences.append(
                replace(
                    base,
                    kind=DisagreementKind.EVENT_MISSING_IN_SHEET,
                    score_element_id=_first_element_id(score_event),
                    score_reading=_single_reading(problem.first[step.first_index]),
                )
            )
        elif sheet_event is not None and step.second_index is not None:
            differences.append(
                replace(
                    base,
                    kind=DisagreementKind.EVENT_MISSING_IN_SCORE,
                    previous_element_id=previous_element_id,
                    sheet_element_id=_first_element_id(sheet_event),
                    sheet_reading=_single_reading(problem.second[step.second_index]),
                )
            )
        if score_event is not None:
            previous_element_id = _first_element_id(score_event)
    return differences


def _first_element_id(event: Event) -> ElementId:
    """The id of a note or rest; of a chord, the id of its first note."""
    match event:
        case Note() | Rest():
            return event.element_id
        case Chord():
            return event.notes[0].element_id


def _single_reading(content: _Content) -> EventReading | None:
    """The reading of a note or rest; a chord has none a fix could use."""
    return content.readings[0] if len(content.readings) == 1 else None
