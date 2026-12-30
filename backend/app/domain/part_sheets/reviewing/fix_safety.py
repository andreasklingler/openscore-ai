"""Whether a fix from a part sheet leaves bars that can still be written out.

A sheet reading put into the score must not make a voice longer than its bar, or put a
full-measure rest next to other events: the score could then no longer be exported. Such a
difference is shown without a fix. It may get one once another difference in the bar is accepted.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import assert_never

from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.issues.review_issue import SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.score_position import FIRST_MEASURE_INDEX
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures

ASSUMED_BAR_LENGTH = Fraction(1)
"""The length of a bar while no time signature has been printed: that of 4/4."""


def is_safe_fix(*, score: Score, fix: SuggestedFix, measure_id: ElementId) -> bool:
    """Whether every voice of the bar still fits it after the fix.

    Args:
        score: The score the fix is offered for.
        fix: The fix to try; the score is not changed.
        measure_id: The bar the fix edits.
    """
    bar = _bar_with_id(score=score, measure_id=measure_id)
    return bar is not None and _fits_after_fix(bar=bar, fix=fix)


def _bar_with_id(*, score: Score, measure_id: ElementId) -> "_Bar | None":
    for part in score.parts:
        measure_ids = [measure.element_id for measure in part.measures]
        if measure_id in measure_ids:
            index = measure_ids.index(measure_id)
            time_signature = effective_signatures(part)[index].time_signature
            return _Bar(part=part, measure=part.measures[index], time_signature=time_signature)
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Bar:
    """A bar of a part and the time signature in force there."""

    part: Part
    measure: Measure
    time_signature: TimeSignature | None


def _fits_after_fix(*, bar: _Bar, fix: SuggestedFix) -> bool:
    # The fix is tried on the bar alone: copying the whole score for every candidate fix made
    # the review of a long score slow.
    bar_alone = _score_of_one_bar(part=bar.part, measure=bar.measure)
    try:
        fixed_bar = apply_suggested_fix(score=bar_alone, fix=fix)
    except StaleEditError:
        return False
    return _fits(
        before=bar.measure,
        after=fixed_bar.parts[0].measures[0],
        time_signature=bar.time_signature,
    )


def _score_of_one_bar(*, part: Part, measure: Measure) -> Score:
    only_measure = replace(measure, index=FIRST_MEASURE_INDEX)
    # A new part, not a copy: slurs and the shared staff point outside this bar.
    return Score(
        parts=(Part(element_id=part.element_id, name=part.name, measures=(only_measure,)),)
    )


def _fits(*, before: Measure, after: Measure, time_signature: TimeSignature | None) -> bool:
    bar_length = ASSUMED_BAR_LENGTH if time_signature is None else time_signature.measure_length()
    # A bar that was too long already may stay as long as it was.
    allowed = max(bar_length, *(_length(voice.events) for voice in before.voices))
    return all(
        _length(voice.events) <= allowed and not _has_crowded_full_measure_rest(voice.events)
        for voice in after.voices
    )


def _length(events: tuple[Event, ...]) -> Fraction:
    return sum((_event_length(event) for event in events), Fraction(0))


def _event_length(event: Event) -> Fraction:
    match event:
        case Note() | Rest():
            return event.duration.length()
        case Chord():
            return event.notes[0].duration.length()
        case _:
            assert_never(event)


def _has_crowded_full_measure_rest(events: tuple[Event, ...]) -> bool:
    return len(events) > 1 and any(
        isinstance(event, Rest) and event.is_full_measure for event in events
    )
