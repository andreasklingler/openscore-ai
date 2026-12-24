"""Find where an element of a score was read, by its element id.

Review uses this to highlight the element an issue is about on the page image.
"""

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    Provenance,
)
from app.domain.score.model.events import (
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)


class UnknownElementIdError(ValueError):
    """No part, measure or event of the score has the requested element id.

    Callers ask only for ids taken from the same score, so this is a bug, not a user error.
    """


def provenance_of_element(*, score: Score, element_id: ElementId) -> Provenance | None:
    """Return where the element with `element_id` was read.

    Args:
        score: The score that holds the element.
        element_id: The id of a part, measure, note or rest of `score`.

    Returns:
        The provenance of the measure, note or rest; `None` for a part, which spans pages and
        has no provenance of its own.

    Raises:
        UnknownElementIdError: If no element of the score has this id.
    """
    for part in score.parts:
        if part.element_id == element_id:
            return None
        for measure in part.measures:
            measure_provenance = _provenance_in_measure(measure=measure, element_id=element_id)
            if measure_provenance is not None:
                return measure_provenance
    message = f"no element with id {element_id!r} in the score"
    raise UnknownElementIdError(message)


def _provenance_in_measure(*, measure: Measure, element_id: ElementId) -> Provenance | None:
    """The provenance of the measure or one of its events with `element_id`, if there is one."""
    if measure.element_id == element_id:
        return measure.provenance
    for voice in measure.voices:
        for event in voice.events:
            for element in notes_and_rests_of_event(event):
                if element.element_id == element_id:
                    return element.provenance
    return None
