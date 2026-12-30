"""Runs of rest bars that a voice sheet prints as one bar with their number.

The engraver draws only the first bar of a run, so a sign written on a later bar, or at the end
of any bar of the run, would be lost.
"""

from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import Rest
from app.domain.score.model.measure import Measure, events_of_measure
from app.domain.score.model.score import Part
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    effective_signatures,
    signatures_after_measure,
)

SHORTEST_LONG_REST = 2
"""A single rest bar is printed as it is."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LongRest:
    """Rest bars in a row that can be printed as one.

    Attributes:
        first_measure_id: The first of the bars.
        bar_count: How many bars it stands for, at least two.
    """

    first_measure_id: ElementId
    bar_count: int


def long_rests_of_part(part: Part) -> tuple[LongRest, ...]:
    """Bars are combined while the player only rests and has nothing new to read.

    Args:
        part: The part as its sheet prints it.

    Returns:
        The long rests in score order.
    """
    return tuple(
        LongRest(first_measure_id=run[0].element_id, bar_count=len(run))
        for run in _runs_of_rest_bars(part)
        if len(run) >= SHORTEST_LONG_REST
    )


def _runs_of_rest_bars(part: Part) -> list[list[Measure]]:
    """The rest bars that can be drawn as one, run by run."""
    runs: list[list[Measure]] = [[]]
    signatures_before: EffectiveSignatures | None = None
    for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
        if _starts_something_new(measure=measure, before=signatures_before, now=signatures):
            runs.append([])
        if _can_be_hidden(measure):
            runs[-1].append(measure)
        else:
            runs.append([])
        if _ends_with_bar_line_sign(measure):
            runs.append([])
        signatures_before = signatures_after_measure(signatures=signatures, measure=measure)
    return [run for run in runs if run]


def _can_be_hidden(measure: Measure) -> bool:
    """A rest bar may be part of a long rest unless a sign belongs to it alone.

    Endings, "Fine", "To Coda", D.C. and D.S. are read at their own bar.
    """
    jump_marks = measure.jump_marks
    has_jump_sign_at_its_end = (
        jump_marks.ends_at_fine or jump_marks.leaves_for_coda or jump_marks.jump is not None
    )
    is_under_ending = bool(measure.repeat_marks.ending_numbers)
    return is_rest_bar(measure) and not (has_jump_sign_at_its_end or is_under_ending)


def is_rest_bar(measure: Measure) -> bool:
    """A rest bar holds only rests, at least one, and none of them has a fermata.

    A bar in which nothing was read is not a rest bar: it may hold notes on the sheet.
    """
    events = events_of_measure(measure)
    if not events:
        return False
    return all(isinstance(event, Rest) and not event.has_fermata for event in events)


def _starts_something_new(
    *, measure: Measure, before: EffectiveSignatures | None, now: EffectiveSignatures
) -> bool:
    """Something to read at or over the start of a bar keeps it apart from the bar before.

    A clef or key that the sheet only writes again at a new line is nothing new.
    """
    changes_signature = before is not None and (
        before.clefs != now.clefs
        or before.key_signature != now.key_signature
        or before.time_signature != now.time_signature
    )
    has_direction = bool(measure.directions)
    has_sign = (
        measure.repeat_marks.starts_repeat
        or measure.jump_marks.has_segno
        or measure.jump_marks.starts_coda
    )
    return changes_signature or has_direction or has_sign


def _ends_with_bar_line_sign(measure: Measure) -> bool:
    """A repeat sign or double bar line at the end of a bar keeps the next bar apart."""
    return measure.repeat_marks.ends_repeat or measure.closing_bar_line is not None
