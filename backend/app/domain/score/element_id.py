"""Stable ids for parts, measures and events.

An issue, a highlight on the page image and a fix all point at the same element through its id.
"""

import re
from typing import NewType

from app.domain.validation import InvalidDomainValueError

ElementId = NewType("ElementId", str)
"""Id of a part, measure, note or rest, unique within a `Score`, e.g. `P1-pg3-m2-v1-e4`."""

# A valid XML id that music21 keeps: an ASCII letter first, then ASCII letters, digits and `-`.
_ELEMENT_ID_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9-]*")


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
