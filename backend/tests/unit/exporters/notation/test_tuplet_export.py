"""Tuplets in the MusicXML export."""

from xml.etree import ElementTree

import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)
from tests.unit.exporters.score_builders import (
    C4,
    D4,
    E4,
    HALF,
    measure_of,
    note_of,
    rest_of,
    score_of,
)

TRIPLET_EIGHTH = Duration(
    note_value=NoteValue.EIGHTH, tuplet=TupletRatio(actual_notes=3, normal_notes=2)
)


QUARTER_TRIPLET = Duration(
    note_value=NoteValue.QUARTER, tuplet=TupletRatio(actual_notes=3, normal_notes=2)
)
SIXTEENTH_TRIPLET = Duration(
    note_value=NoteValue.SIXTEENTH, tuplet=TupletRatio(actual_notes=3, normal_notes=2)
)


def test_a_triplet_is_written_with_its_ratio_and_bracket() -> None:
    events = (
        note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=TRIPLET_EIGHTH),
        rest_of(element_id="P1-pg1-m1-v1-e2", duration=TRIPLET_EIGHTH),
        note_of(element_id="P1-pg1-m1-v1-e3", pitch=E4, duration=TRIPLET_EIGHTH),
        note_of(element_id="P1-pg1-m1-v1-e4", pitch=D4),
        note_of(element_id="P1-pg1-m1-v1-e5", pitch=D4, duration=HALF),
    )

    musicxml = musicxml_from_score(score_of((measure_of(index=0, events=events),)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    notes = list(root.iter("note"))
    ratios = [
        (
            note.findtext("time-modification/actual-notes"),
            note.findtext("time-modification/normal-notes"),
        )
        for note in notes
    ]
    assert ratios == [("3", "2"), ("3", "2"), ("3", "2"), (None, None), (None, None)]
    assert [tuplet.get("type") for tuplet in root.iter("tuplet")] == ["start", "stop"]


@pytest.mark.parametrize(
    ("durations", "expected_brackets"),
    [
        ([QUARTER_TRIPLET] * 3, ["start", None, "stop"]),
        ([SIXTEENTH_TRIPLET] * 6, ["start", None, "stop", "start", None, "stop"]),
        ([QUARTER_TRIPLET, TRIPLET_EIGHTH] * 2, ["start", "stop", "start", "stop"]),
    ],
)
def test_each_tuplet_gets_its_own_bracket(
    durations: list[Duration], expected_brackets: list[str | None]
) -> None:
    events = tuple(
        note_of(element_id=f"P1-pg1-m1-v1-e{number}", pitch=C4, duration=duration)
        for number, duration in enumerate(durations, start=1)
    )

    musicxml = musicxml_from_score(score_of((measure_of(index=0, events=events),)))

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    notes = [note for note in root.iter("note") if note.find("pitch") is not None]
    tuplets = [note.find("notations/tuplet") for note in notes]
    assert [None if tuplet is None else tuplet.get("type") for tuplet in tuplets] == (
        expected_brackets
    )
