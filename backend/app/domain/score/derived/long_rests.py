"""Runs of rest bars that a voice sheet prints as one bar with their number."""

from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.jumps import NO_JUMP_MARKS
from app.domain.score.model.events import Rest
from app.domain.score.model.measure import Measure, events_of_measure
from app.domain.score.model.score import Part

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
    long_rests: list[LongRest] = []
    run: list[Measure] = []
    for measure in part.measures:
        if run and not _continues_rest(measure):
            long_rests.extend(_long_rest_of_run(run))
            run = []
        if not is_rest_bar(measure):
            continue
        run.append(measure)
        if _has_sign_at_its_end(measure):
            long_rests.extend(_long_rest_of_run(run))
            run = []
    long_rests.extend(_long_rest_of_run(run))
    return tuple(long_rests)


def is_rest_bar(measure: Measure) -> bool:
    """A rest bar holds only rests, at least one, and none of them has a fermata.

    A bar in which nothing was read is not a rest bar: it may hold notes on the sheet.
    """
    events = events_of_measure(measure)
    if not events:
        return False
    return all(isinstance(event, Rest) and not event.has_fermata for event in events)


def _continues_rest(measure: Measure) -> bool:
    """A rest bar joins the bars before it if nothing to read stands at or over it."""
    has_new_signature = (
        measure.printed_time_signature is not None
        or measure.printed_key_signature is not None
        or bool(measure.printed_clefs)
    )
    has_sign_at_its_start = (
        measure.repeat_marks.starts_repeat
        or bool(measure.repeat_marks.ending_numbers)
        or measure.jump_marks.has_segno
        or measure.jump_marks.starts_coda
    )
    has_direction = bool(measure.directions)
    return is_rest_bar(measure) and not (
        has_new_signature or has_sign_at_its_start or has_direction
    )


def _has_sign_at_its_end(measure: Measure) -> bool:
    """A repeat, ending, jump or double bar line keeps the next bar apart."""
    has_jump_sign = measure.jump_marks != NO_JUMP_MARKS
    return (
        measure.repeat_marks.ends_repeat
        or bool(measure.repeat_marks.ending_numbers)
        or has_jump_sign
        or measure.closing_bar_line is not None
    )


def _long_rest_of_run(run: list[Measure]) -> tuple[LongRest, ...]:
    """The long rest of a run of rest bars; none if the run is too short."""
    if len(run) < SHORTEST_LONG_REST:
        return ()
    return (LongRest(first_measure_id=run[0].element_id, bar_count=len(run)),)
