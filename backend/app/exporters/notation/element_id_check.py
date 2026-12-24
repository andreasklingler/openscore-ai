"""Check that a written MusicXML file carries every element id exactly once.

The review screen highlights notes by these ids. music21 silently drops ids it cannot write,
and neither music21 nor Verovio notices duplicates, so the exporter checks its own output.
"""

from collections import Counter
from xml.etree import ElementTree

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.score import (
    Score,
    element_ids_in_parts,
)

_ELEMENTS_WITH_OUR_IDS = ("measure", "note")
"""MusicXML elements that carry our ids. Rests are `note` elements too.

Part ids are not among them: MusicXML part ids are written by music21 and nothing points at
them.
"""


class ElementIdsNotWrittenError(Exception):
    """The written MusicXML misses an element id or has one twice. This is a bug in export."""


def require_element_ids_written_once(*, score: Score, musicxml: bytes) -> None:
    """Check that every measure, note and rest id of `score` is in `musicxml` exactly once.

    Args:
        score: The score that was exported.
        musicxml: The written file.

    Raises:
        ElementIdsNotWrittenError: If an id is missing or written more than once.
    """
    written_id_counts = _written_element_id_counts(musicxml)
    expected_ids = _measure_and_event_ids(score)
    missing_ids = [element_id for element_id in expected_ids if written_id_counts[element_id] == 0]
    repeated_ids = [element_id for element_id in expected_ids if written_id_counts[element_id] > 1]
    if missing_ids or repeated_ids:
        message = (
            f"MusicXML export lost element ids {missing_ids} "
            f"and wrote element ids {repeated_ids} more than once"
        )
        raise ElementIdsNotWrittenError(message)


def _written_element_id_counts(musicxml: bytes) -> Counter[str]:
    # S314 warns about parsing untrusted XML. These are the bytes we just wrote ourselves.
    root = ElementTree.fromstring(musicxml)  # noqa: S314
    written_ids: Counter[str] = Counter()
    for element_name in _ELEMENTS_WITH_OUR_IDS:
        for element in root.iter(element_name):
            element_id = element.get("id")
            if element_id is not None:
                written_ids[element_id] += 1
    return written_ids


def _measure_and_event_ids(score: Score) -> list[ElementId]:
    part_ids = {part.element_id for part in score.parts}
    all_ids = element_ids_in_parts(score.parts)
    return [element_id for element_id in all_ids if element_id not in part_ids]
