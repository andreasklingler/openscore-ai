"""Repeats and endings in the MusicXML export and the sounding notes."""

from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree

import pytest

from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.repeats import (
    RepeatMarks,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.score.views.playback_order import (
    playback_order,
    repeat_marks_of_parts,
)
from app.exporters.notation.music21_export import (
    MidiSettings,
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.sound.sounding_notes import (
    sounding_voice_lines,
)
from tests.unit.exporters.score_builders import (
    C4,
    D4,
    E4,
    WHOLE,
    measure_of,
    note_of,
    score_of,
    tied_note_of,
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


def played_notes(score: Score) -> list[tuple[Pitch, Fraction, Fraction]]:
    [voice_line] = sounding_voice_lines(
        score.parts[0], measure_order=playback_order(repeat_marks_of_parts(score.parts))
    )
    return [(note.pitch, note.start, note.length) for note in voice_line.notes]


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


def test_a_tie_into_a_repeated_measure_sounds_again_on_the_second_pass() -> None:
    first = measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks())
    tied = tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=WHOLE)
    repeated = measure_with_one_note(
        index=1, pitch=C4, repeat_marks=RepeatMarks(starts_repeat=True, ends_repeat=True)
    )
    measures = (replace(first, voices=measure_of(index=0, events=(tied,)).voices), repeated)

    assert played_notes(score_of(measures)) == [(C4, 0, 2), (C4, 2, 1)]


def test_a_tie_out_of_the_first_ending_does_not_swallow_the_second() -> None:
    before = measure_with_one_note(index=0, pitch=E4, repeat_marks=RepeatMarks())
    tied = tied_note_of(element_id="P1-pg1-m2-v1-e1", pitch=C4, duration=WHOLE)
    first_ending = replace(
        measure_of(index=1, events=(tied,)),
        repeat_marks=RepeatMarks(ending_numbers=(1,), ends_repeat=True),
    )
    second_ending = measure_with_one_note(
        index=2, pitch=C4, repeat_marks=RepeatMarks(ending_numbers=(2,))
    )

    notes = played_notes(score_of((before, first_ending, second_ending)))

    assert notes == [(E4, 0, 1), (C4, 1, 1), (E4, 2, 1), (C4, 3, 1)]


def test_an_overfull_measure_keeps_its_notes_with_it() -> None:
    notes = (
        note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=WHOLE),
        note_of(element_id="P1-pg1-m1-v1-e2", pitch=D4),
    )
    first_ending = replace(
        measure_of(index=0, events=notes),
        repeat_marks=RepeatMarks(ending_numbers=(1,), ends_repeat=True),
    )
    second_ending = measure_with_one_note(
        index=1, pitch=E4, repeat_marks=RepeatMarks(ending_numbers=(2,))
    )

    pitches = [pitch for pitch, _, _ in played_notes(score_of((first_ending, second_ending)))]

    assert pitches == [C4, D4, E4]


def test_midi_is_written_for_a_score_with_repeats() -> None:
    plain = score_of((measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks()),))
    repeated = score_of(
        (measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks(ends_repeat=True)),)
    )
    settings = MidiSettings(tempo_in_quarter_notes_per_minute=120, general_midi_program=0)

    assert len(midi_from_score(score=repeated, settings=settings)) > len(
        midi_from_score(score=plain, settings=settings)
    )


@pytest.mark.parametrize(
    ("closing_bar_line", "bar_style"),
    [(ClosingBarLine.DOUBLE, "light-light"), (ClosingBarLine.FINAL, "light-heavy")],
)
def test_a_double_or_final_bar_line_is_written(
    closing_bar_line: ClosingBarLine, bar_style: str
) -> None:
    measure = measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks())
    score = score_of((replace(measure, closing_bar_line=closing_bar_line),))

    root = ElementTree.fromstring(musicxml_from_score(score))  # noqa: S314 - our own output

    assert [style.text for style in root.iter("bar-style")] == [bar_style]


def test_a_repeat_sign_takes_the_place_of_a_final_bar_line() -> None:
    measure = measure_with_one_note(index=0, pitch=C4, repeat_marks=RepeatMarks(ends_repeat=True))
    score = score_of((replace(measure, closing_bar_line=ClosingBarLine.FINAL),))

    root = ElementTree.fromstring(musicxml_from_score(score))  # noqa: S314 - our own output

    assert [repeat.get("direction") for repeat in root.iter("repeat")] == ["backward"]
