"""Which part of the score each part of a scan is."""

from dataclasses import dataclass

from app.domain.placement.bar_tokens import common_count, part_pitches
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class PartMatch:
    """One part of a scan and the part of the score it is."""

    scan_part_id: ElementId
    score_part_id: ElementId


def part_matches(*, score: Score, scan_score: Score) -> tuple[PartMatch, ...] | None:
    """The score part of every scan part; None if it cannot be told.

    A scan with all parts has them in the score's order. A scan with one part is the score
    part it has the most notes in common with, if exactly one has the most.
    """
    if len(scan_score.parts) == len(score.parts):
        return tuple(
            PartMatch(scan_part_id=scan_part.element_id, score_part_id=score_part.element_id)
            for scan_part, score_part in zip(scan_score.parts, score.parts, strict=True)
        )
    if len(scan_score.parts) != 1:
        return None
    scan_part = scan_score.parts[0]
    closest = _closest_part(parts=score.parts, scan_part=scan_part)
    if closest is None:
        return None
    return (PartMatch(scan_part_id=scan_part.element_id, score_part_id=closest.element_id),)


def _closest_part(*, parts: tuple[Part, ...], scan_part: Part) -> Part | None:
    """The one part with the most notes in common with the scan part, if there is one."""
    scan_pitches = part_pitches(scan_part)
    shared_counts = [common_count(first=part_pitches(part), second=scan_pitches) for part in parts]
    most_shared = max(shared_counts)
    is_told_apart = most_shared > 0 and shared_counts.count(most_shared) == 1
    if is_told_apart:
        return parts[shared_counts.index(most_shared)]
    return None
