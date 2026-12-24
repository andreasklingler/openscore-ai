"""Tell whether a change makes a bar fit its time signature less well than before.

Two answers about one bar can each be right about a pitch and wrong about a note length; a bar
with too many beats cannot be exported.
"""

from dataclasses import dataclass
from fractions import Fraction

from app.domain.review.model.edits import (
    ScoreEdit,
)
from app.domain.review.rule_checks.rhythm.voice_fit import (
    fit_of_timed_event,
    total_length,
)
from app.domain.score.basics.element_id import (
    ElementId,
    event_id_of_element,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.events import (
    notes_and_rests_of_event,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.score.views.effective_signatures import (
    effective_signatures,
)
from app.domain.score.views.timed_events import (
    timed_voice_events,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _BarPlace:
    part_index: int
    measure_index: int
    time_signature: TimeSignature


class BarLengths:
    """Knows the bar of every event, and compares a bar before and after a change."""

    def __init__(self, *, score: Score) -> None:
        """Note where the events of `score` are; changes must not move them."""
        self._places: dict[ElementId, _BarPlace] = {}
        for part_index, part in enumerate(score.parts):
            for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
                if signatures.time_signature is None:
                    continue
                place = _BarPlace(
                    part_index=part_index,
                    measure_index=measure.index,
                    time_signature=signatures.time_signature,
                )
                for voice in measure.voices:
                    for event in voice.events:
                        first_element = notes_and_rests_of_event(event)[0]
                        self._places[event_id_of_element(first_element.element_id)] = place

    def worsens(self, *, before: Score, after: Score, edits: tuple[ScoreEdit, ...]) -> bool:
        """Whether a voice of an edited bar gets further from filling it, or too long."""
        places = {
            self._places[event_id]
            for event_id in (event_id_of_element(edit.element_id) for edit in edits)
            if event_id in self._places
        }
        return any(
            abs(new_excess) > abs(old_excess) or new_excess > max(old_excess, 0)
            for place in places
            for old_excess, new_excess in zip(
                _voice_excesses(score=before, place=place),
                _voice_excesses(score=after, place=place),
                strict=True,
            )
        )


def _voice_excesses(*, score: Score, place: _BarPlace) -> list[Fraction]:
    """How much longer each voice is than the time signature asks for; negative if shorter."""
    measure = score.parts[place.part_index].measures[place.measure_index]
    wanted = place.time_signature.measure_length()
    excesses: list[Fraction] = []
    for voice in measure.voices:
        events = timed_voice_events(
            voice=voice, measure_index=measure.index, time_signature=place.time_signature
        )
        length = total_length([fit_of_timed_event(event) for event in events])
        excesses.append(length - wanted)
    return excesses
