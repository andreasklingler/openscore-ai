"""Where a player has a free hand to turn the page."""

from itertools import pairwise

from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import Rest
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score


def measure_ids_of_calm_turns(score: Score) -> frozenset[ElementId]:
    """A page turn is calm where every player on the sheet rests just before or just after it.

    Args:
        score: The score of one sheet.

    Returns:
        The ids, in the top part, of the bars that a new page may start with.
    """
    calm_measure_ids: list[ElementId] = []
    measures_by_index = list(zip(*(part.measures for part in score.parts), strict=True))
    for measures_before, measures_after in pairwise(measures_by_index):
        is_rest_before = all(_ends_with_rest(measure) for measure in measures_before)
        is_rest_after = all(_starts_with_rest(measure) for measure in measures_after)
        if is_rest_before or is_rest_after:
            calm_measure_ids.append(measures_after[0].element_id)
    return frozenset(calm_measure_ids)


def _ends_with_rest(measure: Measure) -> bool:
    """Every voice of the bar that was read ends with a rest."""
    last_events = [voice.events[-1] for voice in measure.voices if voice.events]
    return bool(last_events) and all(isinstance(event, Rest) for event in last_events)


def _starts_with_rest(measure: Measure) -> bool:
    """Every voice of the bar that was read starts with a rest."""
    first_events = [voice.events[0] for voice in measure.voices if voice.events]
    return bool(first_events) and all(isinstance(event, Rest) for event in first_events)
