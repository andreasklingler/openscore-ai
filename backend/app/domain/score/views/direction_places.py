"""Where a direction of a note stands: at the note's time, on its staff."""

from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import chain

from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.directions import DirectionPlace, Dynamic, DynamicMark, WordsMark
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.domain.score.views.timed_events import TimedVoiceInMeasure, timed_events


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceInMeasure:
    """A place for a direction and the measure it is in."""

    measure: Measure
    place: DirectionPlace


def direction_place_of(*, score: Score, element_id: ElementId) -> PlaceInMeasure | None:
    """The place of a note or rest; None if the score does not have it."""
    for part in score.parts:
        voices = chain.from_iterable(line.measures for line in timed_events(part))
        for voice in voices:
            offset = _offset_of(voice=voice, element_id=element_id)
            if offset is not None:
                place = DirectionPlace(offset=offset, staff_number=voice.staff_number)
                return PlaceInMeasure(measure=part.measures[voice.measure_index], place=place)
    return None


def _offset_of(*, voice: TimedVoiceInMeasure, element_id: ElementId) -> Fraction | None:
    for timed_event in voice.events:
        elements = notes_and_rests_of_event(timed_event.event)
        if element_id in (element.element_id for element in elements):
            return timed_event.position.offset
    return None


def dynamic_at(*, measure: Measure, place: DirectionPlace) -> Dynamic | None:
    """The dynamic that stands at this place, if any."""
    for direction in measure.directions:
        if isinstance(direction, DynamicMark) and direction.place == place:
            return direction.dynamic
    return None


def measure_with_dynamic(
    *, measure: Measure, place: DirectionPlace, dynamic: Dynamic | None
) -> Measure:
    """The measure with this dynamic at the place, in place of any there; None removes it."""
    others = tuple(
        direction
        for direction in measure.directions
        if not (isinstance(direction, DynamicMark) and direction.place == place)
    )
    added = () if dynamic is None else (DynamicMark(place=place, dynamic=dynamic),)
    return replace(measure, directions=(*others, *added))


def words_at(*, measure: Measure, place: DirectionPlace) -> str:
    """The tempo or other words that stand at this place; empty without any."""
    texts = (
        direction.text
        for direction in measure.directions
        if isinstance(direction, WordsMark) and direction.place == place
    )
    return " ".join(texts)


def measure_with_words(*, measure: Measure, place: DirectionPlace, words: str) -> Measure:
    """The measure with these words at the place, in place of any there; empty removes them."""
    others = tuple(
        direction
        for direction in measure.directions
        if not (isinstance(direction, WordsMark) and direction.place == place)
    )
    added = (WordsMark(place=place, text=words),) if words else ()
    return replace(measure, directions=(*others, *added))
