import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.views.tuplet_groups import (
    tuplet_groups,
)
from tests.unit.exporters.score_builders import rest_of

TRIPLET = TupletRatio(actual_notes=3, normal_notes=2)
DUPLET = TupletRatio(actual_notes=2, normal_notes=3)

PLAIN_QUARTER = Duration(note_value=NoteValue.QUARTER)
HALF_TRIPLET = Duration(note_value=NoteValue.HALF, tuplet=TRIPLET)
QUARTER_TRIPLET = Duration(note_value=NoteValue.QUARTER, tuplet=TRIPLET)
EIGHTH_TRIPLET = Duration(note_value=NoteValue.EIGHTH, tuplet=TRIPLET)
SIXTEENTH_TRIPLET = Duration(note_value=NoteValue.SIXTEENTH, tuplet=TRIPLET)
EIGHTH_DUPLET = Duration(note_value=NoteValue.EIGHTH, tuplet=DUPLET)


@pytest.mark.parametrize(
    ("durations", "expected_groups"),
    [
        ([QUARTER_TRIPLET] * 3, [(0, 2, NoteValue.QUARTER)]),
        ([SIXTEENTH_TRIPLET] * 6, [(0, 2, NoteValue.SIXTEENTH), (3, 5, NoteValue.SIXTEENTH)]),
        (
            [QUARTER_TRIPLET, EIGHTH_TRIPLET] * 2,
            [(0, 1, NoteValue.EIGHTH), (2, 3, NoteValue.EIGHTH)],
        ),
        ([EIGHTH_DUPLET] * 2, [(0, 1, NoteValue.EIGHTH)]),
        ([EIGHTH_TRIPLET, EIGHTH_TRIPLET, PLAIN_QUARTER], [(0, 1, NoteValue.EIGHTH)]),
        ([PLAIN_QUARTER, HALF_TRIPLET], [(1, 1, NoteValue.HALF)]),
    ],
)
def test_a_group_ends_once_it_adds_up(
    durations: list[Duration], expected_groups: list[tuple[int, int, NoteValue]]
) -> None:
    events = [
        rest_of(element_id=f"P1-pg1-m1-v1-e{number}", duration=duration)
        for number, duration in enumerate(durations, start=1)
    ]

    groups = tuplet_groups(events)

    found = [(group.first_event_index, group.last_event_index, group.unit) for group in groups]
    assert found == expected_groups
