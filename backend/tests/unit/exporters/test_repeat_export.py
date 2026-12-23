"""Repeats and endings in the MusicXML export and the sounding notes."""

from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree

from app.domain.score.measure import Measure
from app.domain.score.pitch import Pitch
from app.domain.score.repeats import RepeatMarks
from app.domain.score.score import Score
from app.domain.score.views.playback_order import playback_order, repeat_marks_of_parts
from app.exporters.music21_export import musicxml_from_score
from app.exporters.sounding_notes import sounding_voice_lines
from tests.unit.exporters.score_builders import (
    C4,
    D4,
    E4,
    WHOLE,
    measure_of,
    note_of,
    score_of,
)


def measure_with_one_note(*, index: int, pitch: Pitch, repeat_marks: RepeatMarks) -> Measure:
    note = note_of(element_id=f"P1-pg1-m{index + 1}-v1-e1", pitch=pitch, duration=WHOLE)
    return replace(measure_of(index=index, events=(note,)), repeat_marks=repeat_marks)


def score_with_two_endings() -> Score:
    return score_of(
        (
            measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks(starts_repeat=True)),
            measure_with_one_note(
                index=1,
                pitch=D4,
                repeat_marks=RepeatMarks(ending_numbers=(1,), ends_repeat=True),
            ),
            measure_with_one_note(index=2, pitch=E4, repeat_marks=RepeatMarks(ending_numbers=(2,))),
        )
    )


def test_repeat_signs_and_endings_are_written() -> None:
    musicxml = musicxml_from_score(score_with_two_endings())

    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    repeats = [repeat.get("direction") for repeat in root.iter("repeat")]
    endings = [(ending.get("number"), ending.get("type")) for ending in root.iter("ending")]
    assert repeats == ["forward", "backward"]
    assert endings == [("1", "start"), ("1", "stop"), ("2", "start"), ("2", "stop")]


def test_the_sounding_notes_follow_the_repeat_and_the_endings() -> None:
    score = score_with_two_endings()

    [voice_line] = sounding_voice_lines(
        score.parts[0], measure_order=playback_order(repeat_marks_of_parts(score.parts))
    )

    assert [note.pitch for note in voice_line.notes] == [C4, D4, C4, E4]
    assert [note.start for note in voice_line.notes] == [Fraction(n) for n in range(4)]
