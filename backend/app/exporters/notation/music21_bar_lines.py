"""Double and final bar lines in the MusicXML export."""

from collections.abc import Sequence
from typing import assert_never

from music21 import bar as music21_bar
from music21 import stream as music21_stream

from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.model.measure import (
    Measure,
)


def add_closing_bar_lines(
    *, music21_staff: music21_stream.Part, measures: Sequence[Measure]
) -> None:
    """Put the double and final bar lines of the measures on a written staff.

    Args:
        music21_staff: The staff, holding one music21 measure per measure, in the same order.
        measures: The measures of the part.
    """
    music21_measures = music21_staff.getElementsByClass(music21_stream.Measure)
    for measure, music21_measure in zip(measures, music21_measures, strict=True):
        if measure.closing_bar_line is not None:
            bar_type = _bar_type_of(measure.closing_bar_line)
            music21_measure.rightBarline = music21_bar.Barline(type=bar_type)


def _bar_type_of(bar_line: ClosingBarLine) -> str:
    match bar_line:
        case ClosingBarLine.DOUBLE:
            return "double"
        case ClosingBarLine.FINAL:
            return "final"
        case _:
            assert_never(bar_line)
