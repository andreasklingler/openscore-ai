"""Which part of the score each part of a scan is."""

from dataclasses import dataclass

from app.domain.placement.bar_tokens import common_count, part_tokens
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class PartMatch:
    """One part of a scan and the part of the score it is."""

    scan_part_id: ElementId
    score_part_id: ElementId


def part_matches(*, score: Score, scan_score: Score) -> tuple[PartMatch, ...] | None:
    """The score part of every scan part; None if it cannot be told.

    A scan with all parts has them in the score's order. A scan with one part is matched to
    the score part it has the most notes in common with.
    """
    if len(scan_score.parts) == len(score.parts):
        return tuple(
            PartMatch(scan_part_id=scan_part.element_id, score_part_id=score_part.element_id)
            for scan_part, score_part in zip(scan_score.parts, score.parts, strict=True)
        )
    if len(scan_score.parts) == 1:
        scan_part = scan_score.parts[0]
        closest = _closest_part(parts=score.parts, scan_part=scan_part)
        return (PartMatch(scan_part_id=scan_part.element_id, score_part_id=closest.element_id),)
    return None


def _closest_part(*, parts: tuple[Part, ...], scan_part: Part) -> Part:
    """The first of the parts with the most notes in common with the scan part."""
    scan_tokens = part_tokens(scan_part)

    def shared_with_scan(part: Part) -> int:
        return common_count(first=part_tokens(part), second=scan_tokens)

    return max(parts, key=shared_with_scan)
