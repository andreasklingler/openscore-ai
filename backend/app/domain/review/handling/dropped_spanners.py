"""Bring back the slurs and hairpins that went with notes which an undo restores."""

from dataclasses import replace

from app.domain.score.basics.element_id import ElementId, VoiceId
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.score import Part, Score, voices_by_id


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
    return frozenset(
        element.element_id
        for voice_id in voice_ids
        for event in voices[voice_id].events
        for element in notes_and_rests_of_event(event)
    )


def _part_with_dropped_spanners(
    *, part: Part, part_before: Part, restored_ids: frozenset[ElementId]
) -> Part:
    dropped: list[Spanner] = []
    for spanner in part_before.spanners:
        is_at_restored_note = (
            spanner.start_element_id in restored_ids or spanner.end_element_id in restored_ids
        )
        if is_at_restored_note and spanner not in part.spanners:
            dropped.append(spanner)
    return replace(part, spanners=(*part.spanners, *dropped))
