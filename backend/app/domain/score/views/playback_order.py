"""The order in which the measures are played, with repeats and endings taken."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.repeats import FIRST_ENDING_NUMBER, RepeatMarks
from app.domain.score.score import Part

PLAYS_OF_A_PLAIN_REPEAT = 2


def repeat_marks_of_parts(parts: Sequence[Part]) -> tuple[RepeatMarks, ...]:
    """The repeat marks of each measure index, taken from every part that has them.

    All parts repeat together, so a mark written or read in one part only counts for all.
    """
    measures_by_index = zip(*(part.measures for part in parts), strict=True)
    return tuple(
        RepeatMarks(
            starts_repeat=any(measure.repeat_marks.starts_repeat for measure in measures),
            ends_repeat=any(measure.repeat_marks.ends_repeat for measure in measures),
            ending_numbers=tuple(
                sorted(
                    {
                        number
                        for measure in measures
                        for number in measure.repeat_marks.ending_numbers
                    }
                )
            ),
        )
        for measures in measures_by_index
    )


@dataclass(kw_only=True)
class _Playback:
    """Where the playing is: the measure, and how often the current repeat was entered."""

    index: int = 0
    repeat_start_index: int = 0
    pass_number: int = FIRST_ENDING_NUMBER
    in_ending: bool = False


def playback_order(repeat_marks: Sequence[RepeatMarks]) -> tuple[int, ...]:
    """Return the measure indexes in the order they are played.

    A repeat goes back to its start sign, or to the end of the repeat before. A plain repeat is
    played twice. With endings, the music is repeated once for every ending number.

    Args:
        repeat_marks: The marks of each measure, in written order.
    """
    playback = _Playback()
    order: list[int] = []
    while playback.index < len(repeat_marks):
        marks = repeat_marks[playback.index]
        if _leaves_the_endings(playback=playback, marks=marks):
            _start_section(playback)
        if marks.starts_repeat and playback.index != playback.repeat_start_index:
            _start_section(playback)
        if _is_skipped(playback=playback, marks=marks):
            playback.in_ending = True
            playback.index += 1
            continue
        playback.in_ending = bool(marks.ending_numbers)
        order.append(playback.index)
        _move_on(playback=playback, marks=marks)
    return tuple(order)


def _leaves_the_endings(*, playback: _Playback, marks: RepeatMarks) -> bool:
    return playback.in_ending and not marks.ending_numbers


def _is_skipped(*, playback: _Playback, marks: RepeatMarks) -> bool:
    """Whether the measure belongs to an ending of another pass.

    An ending with no first ending or repeat before it, likely a misread number, is played, so
    that no music is lost.
    """
    if not marks.ending_numbers or playback.pass_number in marks.ending_numbers:
        return False
    return playback.in_ending or playback.pass_number > FIRST_ENDING_NUMBER


def _start_section(playback: _Playback) -> None:
    """Start a new stretch of music that may be repeated, at the current measure."""
    playback.repeat_start_index = playback.index
    playback.pass_number = FIRST_ENDING_NUMBER
    playback.in_ending = False


def _move_on(*, playback: _Playback, marks: RepeatMarks) -> None:
    """Go to the next measure, or back to the start of the repeat."""
    if not marks.ends_repeat:
        playback.index += 1
        return
    last_pass_that_returns = max(marks.ending_numbers, default=PLAYS_OF_A_PLAIN_REPEAT - 1)
    if playback.pass_number <= last_pass_that_returns:
        playback.index = playback.repeat_start_index
        playback.pass_number += 1
        playback.in_ending = False
        return
    playback.index += 1
    if not marks.ending_numbers:
        _start_section(playback)
