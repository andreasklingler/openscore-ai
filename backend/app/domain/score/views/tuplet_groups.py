"""Which notes of a voice belong to one tuplet.

The score only says of each note or rest which ratio it has. A group is complete once its
written lengths add up to `actual_notes` notes of one value, e.g. three eighths, or a quarter
and an eighth, for a triplet. A group that never adds up ends where the ratio changes.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.model.events import (
    Event,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TupletGroup:
    """One tuplet of a voice.

    Attributes:
        first_event_index: The index of its first event in the voice.
        last_event_index: The index of its last event; the same one in a group of one.
        unit: The note value the group counts in, e.g. eighth for a triplet of eighths.
    """

    first_event_index: int
    last_event_index: int
    unit: NoteValue


@dataclass(frozen=True, slots=True, kw_only=True)
class _OpenGroup:
    """A group that has not added up yet."""

    ratio: TupletRatio
    first_event_index: int
    written_length: Fraction
    shortest_written: Duration


def tuplet_groups(events: Sequence[Event]) -> tuple[TupletGroup, ...]:
    """Split the tuplet events of one voice into their groups, in time order."""
    groups: list[TupletGroup] = []
    open_group: _OpenGroup | None = None
    for event_index, event in enumerate(events):
        ratio = event.duration.tuplet
        if open_group is not None and ratio != open_group.ratio:
            groups.append(
                _unfinished_group(open_group=open_group, last_event_index=event_index - 1)
            )
            open_group = None
        if ratio is None:
            continue
        written = replace(event.duration, tuplet=None)
        event_alone = _OpenGroup(
            ratio=ratio,
            first_event_index=event_index,
            written_length=written.length(),
            shortest_written=written,
        )
        open_group = _joined(open_group=open_group, next_event=event_alone)
        unit = _unit_the_group_adds_up_to(open_group)
        if unit is not None:
            groups.append(
                TupletGroup(
                    first_event_index=open_group.first_event_index,
                    last_event_index=event_index,
                    unit=unit,
                )
            )
            open_group = None
    if open_group is not None:
        groups.append(_unfinished_group(open_group=open_group, last_event_index=len(events) - 1))
    return tuple(groups)


def _joined(*, open_group: _OpenGroup | None, next_event: _OpenGroup) -> _OpenGroup:
    if open_group is None:
        return next_event
    shortest = min((open_group.shortest_written, next_event.shortest_written), key=Duration.length)
    return replace(
        open_group,
        written_length=open_group.written_length + next_event.written_length,
        shortest_written=shortest,
    )


def _unit_the_group_adds_up_to(group: _OpenGroup) -> NoteValue | None:
    """The note value the group holds `actual_notes` of, if it adds up to one by now.

    A unit shorter than the shortest note does not count: one eighth is two sixteenths, but it
    is only half of a duplet of eighths.
    """
    unit_length = group.written_length / group.ratio.actual_notes
    shortest_value = Duration(note_value=group.shortest_written.note_value)
    if unit_length < shortest_value.length():
        return None
    return next(
        (value for value in NoteValue if Duration(note_value=value).length() == unit_length), None
    )


def _unfinished_group(*, open_group: _OpenGroup, last_event_index: int) -> TupletGroup:
    return TupletGroup(
        first_event_index=open_group.first_event_index,
        last_event_index=last_event_index,
        unit=open_group.shortest_written.note_value,
    )
