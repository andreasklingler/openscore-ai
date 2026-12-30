"""Bring back the slurs and hairpins that went with notes which an undo restores."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId, VoiceId
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Event, notes_and_rests_of_event
from app.domain.score.model.score import Part, Score, events_now_and_as_read, voices_by_id


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneCorrection:
    """The scores around a correction and the voices its undo restores."""

    score_before: Score
    score_after: Score
    voice_ids: frozenset[VoiceId]


def score_with_dropped_spanners(*, score: Score, undone: UndoneCorrection) -> Score:
    """Return the score with the spanners at the notes of the restored voices.

    One that the correction moved to another note goes back to where it was.
    """
    restored_ids = _element_ids_of(score=undone.score_before, voice_ids=undone.voice_ids)
    parts = tuple(
        _part_with_dropped_spanners(
            part=_part_without_made_spanners(
                part=part, part_before=part_before, part_after=part_after
            ),
            part_before=part_before,
            restored_ids=restored_ids,
        )
        for part, part_before, part_after in zip(
            score.parts, undone.score_before.parts, undone.score_after.parts, strict=True
        )
    )
    return replace(score, parts=parts)


def _part_without_made_spanners(*, part: Part, part_before: Part, part_after: Part) -> Part:
    """Take away what the correction made, such as a moved slur, before the old ones return."""
    made = set(part_after.spanners) - set(part_before.spanners)
    spanners = tuple(spanner for spanner in part.spanners if spanner not in made)
    return replace(part, spanners=spanners)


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
