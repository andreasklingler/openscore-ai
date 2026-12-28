"""Stable ids for parts, measures and events.

An issue, a highlight on the page image and a fix all point at the same element through its id.
"""

import re
from typing import NewType

from app.domain.shared.validation import InvalidDomainValueError

ElementId = NewType("ElementId", str)
"""Id of a part, measure, note or rest, unique within a `Score`, e.g. `P1-pg3-m2-v1-e4`."""

# A valid XML id that music21 keeps: an ASCII letter first, then ASCII letters, digits and `-`.
_ELEMENT_ID_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9-]*")

# The prefix of an element of a part sheet, `S2-`, see `app.domain.score.model.source_scores`.
_SOURCE_PREFIX = r"(?:S\d+-)?"
_PART_PREFIX_PATTERN = re.compile(_SOURCE_PREFIX + r"[A-Za-z0-9]+-")

_EVENT_ID_PATTERN = re.compile(
    _SOURCE_PREFIX
    + r"[A-Za-z0-9]+-(?P<measure_place>pg\d+-m\d+)-v\d+-(?P<event_place>e\d+(-n\d+)?)"
)


_CHORD_NOTE_SUFFIX = re.compile(r"-n\d+$")


def element_id_from_text(text: str) -> ElementId:
    """Check the element id format and return `text` as an `ElementId`.

    Args:
        text: The candidate id.

    Returns:
        The same text, typed as `ElementId`.

    Raises:
        InvalidDomainValueError: If the text does not start with an ASCII letter or contains
            anything other than ASCII letters, digits and `-`.
    """
    require_valid_element_id(ElementId(text))
    return ElementId(text)


def require_valid_element_id(element_id: ElementId) -> None:
    """Check the element id format, also for ids made with `ElementId(...)` directly.

    Every element calls this in `__post_init__`, so no element with a malformed id exists.

    Args:
        element_id: The id to check.

    Raises:
        InvalidDomainValueError: If the id does not start with an ASCII letter or contains
            anything other than ASCII letters, digits and `-`.
    """
    if _ELEMENT_ID_PATTERN.fullmatch(element_id) is None:
        message = (
            "an element id must start with an ASCII letter and contain only ASCII letters, "
            f"digits and '-', got {element_id!r}"
        )
        raise InvalidDomainValueError(message)


def element_id_in_part(*, element_id: ElementId, part_id: ElementId) -> ElementId:
    """The same place in another part: the measure `P1-pg3-m5` becomes `P2-pg3-m5`."""
    place = _PART_PREFIX_PATTERN.sub("", element_id, count=1)
    return element_id_from_text(f"{part_id}-{place}")


def event_id_on_voice_line(
    *, event_id: ElementId, part_id: ElementId, voice_number: int
) -> ElementId:
    """The same event on a part's voice line: `P1-pg3-m5-v1-e4` on voice 2 of `P2`.

    Works for a note of a chord too, which ends in its number, e.g. `-e4-n2`.

    Raises:
        InvalidDomainValueError: If `event_id` is not the id of a note or rest.
    """
    match = _EVENT_ID_PATTERN.fullmatch(event_id)
    if match is None:
        message = f"not the id of a note or rest: {event_id!r}"
        raise InvalidDomainValueError(message)
    return element_id_from_text(
        f"{part_id}-{match['measure_place']}-v{voice_number}-{match['event_place']}"
    )


def event_id_of_element(element_id: ElementId) -> ElementId:
    """The event an element belongs to: a chord note's id without its note number."""
    return element_id_from_text(_CHORD_NOTE_SUFFIX.sub("", element_id))


VoiceId = NewType("VoiceId", str)
"""One voice of one bar of a part, e.g. `P1-pg1-m1-v1`."""


def voice_id_of_bar(*, measure_id: ElementId, voice_number: int) -> VoiceId:
    """The id of one voice of a bar."""
    return VoiceId(f"{measure_id}-v{voice_number}")


def measure_and_voice_of(voice_id: VoiceId) -> tuple[ElementId, int]:
    """The bar and voice number that `voice_id_of_bar` made the id from."""
    measure_id, voice_number = voice_id.rsplit("-v", maxsplit=1)
    return ElementId(measure_id), int(voice_number)


def voice_id_of_element(element_id: ElementId) -> VoiceId:
    """The bar and voice a note or rest is in."""
    voice_id, _, _ = event_id_of_element(element_id).rpartition("-")
    return VoiceId(voice_id)


def is_event_of_voice(*, element_id: ElementId, measure_id: ElementId, voice_number: int) -> bool:
    """Whether the id is of a note or rest in that voice of the measure."""
    return element_id.startswith(f"{measure_id}-v{voice_number}-")
