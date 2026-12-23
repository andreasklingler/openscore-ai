"""Repeat signs and ending brackets in the MusicXML export."""

# music21's `Stream.insert` has a partly untyped signature, as in `music21_export.py`.
# pyright: reportUnknownMemberType=false

from collections.abc import Sequence
from itertools import groupby

from music21 import bar as music21_bar
from music21 import spanner as music21_spanner
from music21 import stream as music21_stream

from app.domain.score.measure import Measure


def add_repeats(*, music21_staff: music21_stream.Part, measures: Sequence[Measure]) -> None:
    """Put the repeat signs and endings of the measures on a written staff.

    Args:
        music21_staff: The staff, holding one music21 measure per measure, in the same order.
        measures: The measures of the part.
    """
    music21_measures = list(music21_staff.getElementsByClass(music21_stream.Measure))
    paired = list(zip(measures, music21_measures, strict=True))
    for measure, music21_measure in paired:
        if measure.repeat_marks.starts_repeat:
            music21_measure.leftBarline = music21_bar.Repeat(direction="start")
        if measure.repeat_marks.ends_repeat:
            music21_measure.rightBarline = music21_bar.Repeat(direction="end")
    for ending_numbers, group in groupby(
        paired, key=lambda pair: pair[0].repeat_marks.ending_numbers
    ):
        if not ending_numbers:
            continue
        bracketed = [music21_measure for _, music21_measure in group]
        number_text = ",".join(str(number) for number in ending_numbers)
        music21_staff.insert(0, music21_spanner.RepeatBracket(bracketed, number=number_text))


def _ending_numbers_of_pair(pair: tuple[Measure, music21_stream.Measure]) -> tuple[int, ...]:
    measure, _ = pair
    return measure.repeat_marks.ending_numbers
