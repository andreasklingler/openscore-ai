"""Compare a part sheet with its part of the score, bar by bar and note by note.

The bars of both are aligned first, so a bar one side lacks does not make every later bar
differ; rehearsal marks both have are fixed points. Inside a pair of bars the notes and rests
are aligned the same way. Both sides must be written in the same key; a part written an octave
away from the score is recognised and compared at the score's octave. Only one voice of the
sheet is compared, so the second voice of a divisi bar is not checked, and cue notes are not
told apart from the part's own notes.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.part_sheets.comparing.bar_alignment import (
    Context,
    MeasureProblem,
    PartComparison,
    alignment_of,
    score_contents,
    sheet_contents,
    voice_numbered,
    voice_of,
)
from app.domain.part_sheets.comparing.disagreements import DisagreementKind, SourceDisagreement
from app.domain.part_sheets.comparing.event_content import (
    EventContent,
    event_alignment_problem,
    first_element_id,
    is_same_content,
    single_reading,
)
from app.domain.part_sheets.comparing.gap_alignment import AlignmentStep, align_with_gaps
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import Provenance, ProvenanceOrigin, bounding_box_around
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_of_event
from app.domain.score.model.measure import FIRST_VOICE_NUMBER, Measure, Voice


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


def source_disagreements_from_scores(comparison: PartComparison) -> tuple[SourceDisagreement, ...]:
    """Every place where the sheet differs from its part, in the order of the score.

    A run of bars one side lacks is one difference, at its first bar.

    Args:
        comparison: The score, the confirmed part and what was read from the sheet.

    Returns:
        The differences; empty when the score no longer has the part.
    """
    alignment = alignment_of(comparison)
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
    alignment = alignment_of(comparison)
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


def _paired_bar(*, pair: _MeasurePair, context: Context) -> PairedBar:
    score_events = voice_of(measure=pair.score_measure, context=context).events
    sheet_events = voice_numbered(
        measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER
    ).events
    problem = event_alignment_problem(
        score_bar=score_contents(measure=pair.score_measure, context=context),
        sheet_bar=sheet_contents(measure=pair.sheet_measure, context=context),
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


@dataclass(frozen=True, slots=True, kw_only=True)
class _StepFindings:
    """What differs at one step of the bar alignment."""

    found: list[SourceDisagreement]
    is_one_sided: bool
    """Whether only one side has a bar here."""


def _differences_of_steps(
    *, steps: tuple[AlignmentStep, ...], problem: MeasureProblem, context: Context
) -> list[SourceDisagreement]:
    """A run of bars of the same kind that one side lacks is reported once, at its first."""
    disagreements: list[SourceDisagreement] = []
    run_kind: DisagreementKind | None = None
    for findings in _findings_of_steps(steps=steps, problem=problem, context=context):
        # A rest bar only the score has says nothing, so it does not end a run either.
        if findings.is_one_sided and not findings.found:
            continue
        kind = findings.found[0].kind if findings.is_one_sided else None
        continues_run = kind is not None and kind is run_kind
        if not continues_run:
            disagreements.extend(findings.found)
        run_kind = kind
    return disagreements


def _findings_of_steps(
    *, steps: tuple[AlignmentStep, ...], problem: MeasureProblem, context: Context
) -> Iterator[_StepFindings]:
    previous_score_measure: Measure | None = None
    for step in steps:
        if step.first_index is not None:
            previous_score_measure = problem.part.measures[step.first_index]
            yield _findings_at_score_bar(
                score_measure=previous_score_measure,
                sheet_measure=_sheet_measure_at(problem=problem, index=step.second_index),
                context=context,
            )
        elif step.second_index is not None:
            only_sheet = _bar_only_in_sheet(
                sheet_measure=problem.sheet_part.measures[step.second_index],
                neighbour=_Neighbour(
                    measure=previous_score_measure or problem.part.measures[0],
                    is_before_it=previous_score_measure is None,
                ),
                context=context,
            )
            yield _StepFindings(found=[only_sheet], is_one_sided=True)


def _sheet_measure_at(*, problem: MeasureProblem, index: int | None) -> Measure | None:
    return None if index is None else problem.sheet_part.measures[index]


def _findings_at_score_bar(
    *, score_measure: Measure, sheet_measure: Measure | None, context: Context
) -> _StepFindings:
    if sheet_measure is None:
        only_score = _bar_only_in_score(measure=score_measure, context=context)
        return _StepFindings(found=only_score, is_one_sided=True)
    pair = _MeasurePair(score_measure=score_measure, sheet_measure=sheet_measure)
    found = _differences_in_measure(pair=pair, context=context)
    return _StepFindings(found=found, is_one_sided=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Neighbour:
    """The score bar next to a bar only the sheet has."""

    measure: Measure
    is_before_it: bool
    """Whether the sheet's bar comes before this one: it is the score's first."""


def _bar_only_in_sheet(
    *, sheet_measure: Measure, neighbour: _Neighbour, context: Context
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
        voice_number=voice_of(measure=place, context=context).voice_number,
        score_element_id=place.element_id,
        sheet_source_number=context.sheet_source_number,
        sheet_element_id=sheet_measure.element_id,
        sheet_provenance=sheet_measure.provenance,
    )


def _bar_only_in_score(*, measure: Measure, context: Context) -> list[SourceDisagreement]:
    """A bar of rests only is not reported: parts sum those up, so it may just be unexpanded."""
    voice = voice_of(measure=measure, context=context)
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


@dataclass(frozen=True, slots=True, kw_only=True)
class _ComparedBar:
    """The two bars of a pair, as events and as what those say."""

    voice: Voice
    sheet_events: tuple[Event, ...]
    score_bar: tuple[EventContent, ...]
    sheet_bar: tuple[EventContent, ...]
    base: SourceDisagreement


def _differences_in_measure(*, pair: _MeasurePair, context: Context) -> list[SourceDisagreement]:
    """Compare two bars note by note; a sheet bar that was only padded says nothing."""
    if pair.sheet_measure.provenance.origin is ProvenanceOrigin.PADDED:
        return []
    bar = _compared_bar(pair=pair, context=context)
    differences: list[SourceDisagreement] = []
    previous_element_id: ElementId | None = None
    problem = event_alignment_problem(score_bar=bar.score_bar, sheet_bar=bar.sheet_bar)
    for step in align_with_gaps(problem):
        if step.first_index is not None and step.second_index is not None:
            differences.extend(
                _changed_event(bar=bar, score_index=step.first_index, sheet_index=step.second_index)
            )
        elif step.first_index is not None:
            differences.append(_missing_in_sheet(bar=bar, score_index=step.first_index))
        elif step.second_index is not None:
            # Several missed notes in a row share the previous element, in the sheet's order.
            missing = _missing_in_score(bar=bar, sheet_index=step.second_index)
            differences.append(replace(missing, previous_element_id=previous_element_id))
        if step.first_index is not None:
            previous_element_id = first_element_id(bar.voice.events[step.first_index])
    return differences


def _compared_bar(*, pair: _MeasurePair, context: Context) -> _ComparedBar:
    voice = voice_of(measure=pair.score_measure, context=context)
    base = SourceDisagreement(
        kind=DisagreementKind.DIFFERENT_EVENT,
        measure_id=pair.score_measure.element_id,
        voice_number=voice.voice_number,
        score_element_id=pair.score_measure.element_id,
        sheet_source_number=context.sheet_source_number,
        sheet_provenance=pair.sheet_measure.provenance,
    )
    sheet_voice = voice_numbered(measure=pair.sheet_measure, voice_number=FIRST_VOICE_NUMBER)
    return _ComparedBar(
        voice=voice,
        sheet_events=sheet_voice.events,
        score_bar=score_contents(measure=pair.score_measure, context=context),
        sheet_bar=sheet_contents(measure=pair.sheet_measure, context=context),
        base=base,
    )


def _changed_event(
    *, bar: _ComparedBar, score_index: int, sheet_index: int
) -> list[SourceDisagreement]:
    """Return the difference of two aligned events, or nothing where they say the same."""
    first, second = bar.score_bar[score_index], bar.sheet_bar[sheet_index]
    if is_same_content(first=first, second=second):
        return []
    # A fix needs one note or rest on both sides; a chord gets none.
    is_single = len(first.readings) == 1 and len(second.readings) == 1
    difference = replace(
        bar.base,
        score_element_id=first_element_id(bar.voice.events[score_index]),
        sheet_element_id=first_element_id(bar.sheet_events[sheet_index]),
        sheet_provenance=_provenance_of(bar.sheet_events[sheet_index]),
        score_reading=first.readings[0] if is_single else None,
        sheet_reading=second.readings[0] if is_single else None,
    )
    return [difference]


def _missing_in_sheet(*, bar: _ComparedBar, score_index: int) -> SourceDisagreement:
    return replace(
        bar.base,
        kind=DisagreementKind.EVENT_MISSING_IN_SHEET,
        score_element_id=first_element_id(bar.voice.events[score_index]),
        score_reading=single_reading(bar.score_bar[score_index]),
    )


def _missing_in_score(*, bar: _ComparedBar, sheet_index: int) -> SourceDisagreement:
    return replace(
        bar.base,
        kind=DisagreementKind.EVENT_MISSING_IN_SCORE,
        sheet_element_id=first_element_id(bar.sheet_events[sheet_index]),
        sheet_provenance=_provenance_of(bar.sheet_events[sheet_index]),
        sheet_reading=single_reading(bar.sheet_bar[sheet_index]),
    )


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
