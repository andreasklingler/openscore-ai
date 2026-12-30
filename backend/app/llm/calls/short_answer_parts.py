"""The parts of a short answer: reading them one by one and judging how many were understood.

A part is one string or word of an answer. A part that cannot be understood is left out; an
answer with many such parts is rejected as a whole.
"""

import logging
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from app.llm.calls.errors import InvalidLlmOutputError

MAXIMUM_UNREADABLE_SHARE = 0.05
"""When more than this share of the parts cannot be understood, the answer is rejected."""

MINIMUM_UNREADABLE_COUNT = 3
"""Fewer unreadable parts than this never reject an answer: a small one may have one by chance."""

logger = logging.getLogger(__name__)

_PLACE = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")


class UnreadablePartError(ValueError):
    """A part of a short answer that does not follow the format."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadablePartCounts:
    """How many parts of a short answer were understood, and how many were not."""

    readable: int
    unreadable: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadParts[PartT]:
    """The parts of a list of strings that were understood, and how many were not."""

    parts: tuple[PartT, ...]
    counts: ReadablePartCounts


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasurePlaceNumbers:
    """Where a measure is on the page, each number counted from 1."""

    system_number: int
    staff_number: int
    measure_number: int


def read_parts[PartT](*, texts: Sequence[str], read: Callable[[str], PartT]) -> ReadParts[PartT]:
    """Read each text; one that cannot be understood is left out and counted."""
    parts: list[PartT] = []
    for text in texts:
        try:
            parts.append(read(text))
        except (UnreadablePartError, ValidationError):
            continue
    counts = ReadablePartCounts(readable=len(parts), unreadable=len(texts) - len(parts))
    return ReadParts(parts=tuple(parts), counts=counts)


def total_part_counts(counts: Iterable[ReadablePartCounts]) -> ReadablePartCounts:
    """Add up the counts of several lists of parts."""
    all_counts = tuple(counts)
    return ReadablePartCounts(
        readable=sum(count.readable for count in all_counts),
        unreadable=sum(count.unreadable for count in all_counts),
    )


def dropped_measure_counts(counts: ReadablePartCounts) -> ReadablePartCounts:
    """Count every part of a measure that is left out as unreadable, and at least one."""
    part_count = counts.readable + counts.unreadable
    return ReadablePartCounts(readable=0, unreadable=max(part_count, 1))


def measure_place_from_text(text: str) -> MeasurePlaceNumbers:
    """Read `system.staff.measure`, for example `1.2.3`."""
    match = _PLACE.fullmatch(text.strip())
    if match is None:
        raise UnreadablePartError
    system_number, staff_number, measure_number = (int(number) for number in match.groups())
    return MeasurePlaceNumbers(
        system_number=system_number, staff_number=staff_number, measure_number=measure_number
    )


def require_mostly_readable(counts: ReadablePartCounts) -> None:
    """Reject a short answer of which too much cannot be understood.

    Raises:
        InvalidLlmOutputError: The answer has too many unreadable parts.
    """
    unreadable_count = counts.unreadable
    part_count = counts.readable + counts.unreadable
    if unreadable_count:
        logger.warning("AI output has %d unreadable parts of %d", unreadable_count, part_count)
    has_enough_to_judge = unreadable_count >= MINIMUM_UNREADABLE_COUNT
    is_too_many = unreadable_count > part_count * MAXIMUM_UNREADABLE_SHARE
    if has_enough_to_judge and is_too_many:
        message = "Too many parts of the AI output could not be understood."
        raise InvalidLlmOutputError(message=message)
