"""Whether a fix from a part sheet leaves bars that can still be written out.

A sheet reading put into the score must not make a voice longer than its bar, or put a
full-measure rest next to other events: the score could then no longer be exported. Such a
difference is shown without a fix. It may get one once another difference in the bar is accepted.
"""

from fractions import Fraction
from typing import assert_never

from app.domain.review.apply_fix import StaleEditError, apply_suggested_fix
from app.domain.review.issues import SuggestedFix
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.measure import Measure
from app.domain.score.score import Score
from app.domain.score.signatures import TimeSignature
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
    try:
        fixed_score = apply_suggested_fix(score=score, fix=fix)
    except StaleEditError:
        return False
    for part, fixed_part in zip(score.parts, fixed_score.parts, strict=True):
        signatures = effective_signatures(part)
        for index, measure in enumerate(part.measures):
            if measure.element_id == measure_id:
                return _fits(
                    before=measure,
                    after=fixed_part.measures[index],
                    time_signature=signatures[index].time_signature,
                )
    return False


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
