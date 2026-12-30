"""Bring back the slurs and hairpins that went with notes which an undo restores."""

from collections.abc import Iterable, Iterator
from dataclasses import replace

from app.domain.score.basics.element_id import ElementId, VoiceId
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Event, notes_and_rests_of_event
from app.domain.score.model.score import Part, Score, events_now_and_as_read, voices_by_id


def score_with_dropped_spanners(
    *, score: Score, score_before: Score, voice_ids: frozenset[VoiceId]
) -> Score:
    """Return the score with the spanners at the notes of the restored voices."""
    restored_ids = _element_ids_of(score=score_before, voice_ids=voice_ids)
    parts = tuple(
        _part_with_dropped_spanners(part=part, part_before=part_before, restored_ids=restored_ids)
        for part, part_before in zip(score.parts, score_before.parts, strict=True)
    )
    return replace(score, parts=parts)


def _element_ids_of(*, score: Score, voice_ids: frozenset[VoiceId]) -> frozenset[ElementId]:
    voices = voices_by_id(score)
    element_ids: set[ElementId] = set()
    for voice_id in voice_ids:
        element_ids.update(_element_ids_in(voices[voice_id].events))
    return frozenset(element_ids)


def _element_ids_in(events: Iterable[Event]) -> Iterator[ElementId]:
    for event in events:
        yield from (element.element_id for element in notes_and_rests_of_event(event))


def _part_with_dropped_spanners(
    *, part: Part, part_before: Part, restored_ids: frozenset[ElementId]
) -> Part:
    present_ids = frozenset(_element_ids_in(events_now_and_as_read(part.measures)))
    dropped: list[Spanner] = []
    for spanner in part_before.spanners:
        ends = {spanner.start_element_id, spanner.end_element_id}
        is_at_restored_note = (
            spanner.start_element_id in restored_ids or spanner.end_element_id in restored_ids
        )
        # The other end may be gone for good, such as when a later scan replaced its bar.
        has_both_ends = ends <= present_ids
        is_restorable = is_at_restored_note and has_both_ends
        is_missing = spanner not in part.spanners
        if is_restorable and is_missing:
            dropped.append(spanner)
    return replace(part, spanners=(*part.spanners, *dropped))
