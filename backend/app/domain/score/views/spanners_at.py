"""The slurs and hairpins that start at a note or rest; a chord counts as one place."""

from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.spanners import Spanner, SpannerKind
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.score import Part, Score
from app.domain.score.views.timed_events import timed_events


def chord_ids_of(*, part: Part, element_id: ElementId) -> frozenset[ElementId]:
    """The ids of the note's chord, or of the note or rest alone; empty if not in the part."""
    for measure in part.measures:
        for voice in measure.voices:
            for event in voice.events:
                ids = frozenset(element.element_id for element in notes_and_rests_of_event(event))
                if element_id in ids:
                    return ids
    return frozenset()


def part_with_element(*, score: Score, element_id: ElementId) -> Part | None:
    """The part that has the note or rest."""
    for part in score.parts:
        if chord_ids_of(part=part, element_id=element_id):
            return part
    return None


def spanner_from(*, score: Score, element_id: ElementId, kind: SpannerKind) -> Spanner | None:
    """The slur or hairpin of this kind that starts at the note."""
    part = part_with_element(score=score, element_id=element_id)
    if part is None:
        return None
    start_ids = chord_ids_of(part=part, element_id=element_id)
    for spanner in part.spanners:
        if spanner.kind == kind and spanner.start_element_id in start_ids:
            return spanner
    return None


def is_later(*, part: Part, element_id: ElementId, than: ElementId) -> bool:
    """Whether the note is in the same voice as `than` and sounds after it."""
    for line in timed_events(part):
        ids_in_order = [
            element.element_id
            for voice in line.measures
            for timed_event in voice.events
            for element in notes_and_rests_of_event(timed_event.event)
        ]
        if than in ids_in_order:
            chord_ids = chord_ids_of(part=part, element_id=than)
            later = ids_in_order[ids_in_order.index(than) :]
            return element_id in later and element_id not in chord_ids
    return False
