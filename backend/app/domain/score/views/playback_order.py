"""The order in which the measures are played, with repeats, endings and jumps taken."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.jumps import (
    DAL_SEGNO_INSTRUCTIONS,
    NO_JUMP_MARKS,
    JumpInstruction,
    JumpMarks,
    combined_jump_marks,
)
from app.domain.score.repeats import FIRST_ENDING_NUMBER, RepeatMarks, combined_repeat_marks
from app.domain.score.score import Part

PLAYS_OF_A_PLAIN_REPEAT = 2


def repeat_marks_of_parts(parts: Sequence[Part]) -> tuple[RepeatMarks, ...]:
    """The repeat marks of each measure index, taken from every part that has them.

    All parts repeat together, so a mark written or read in one part only counts for all.
    """
    measures_by_index = zip(*(part.measures for part in parts), strict=True)
    return tuple(
        combined_repeat_marks([measure.repeat_marks for measure in measures])
        for measures in measures_by_index
    )


def jump_marks_of_parts(parts: Sequence[Part]) -> tuple[JumpMarks, ...]:
    """The jump marks of each measure index, taken from every part that has them."""
    measures_by_index = zip(*(part.measures for part in parts), strict=True)
    return tuple(
        combined_jump_marks([measure.jump_marks for measure in measures])
        for measures in measures_by_index
    )


@dataclass(kw_only=True)
class _Playback:
    """Where the playing is: the measure, the current repeat and whether D.C. or D.S. was taken."""

    index: int = 0
    repeat_start_index: int = 0
    pass_number: int = FIRST_ENDING_NUMBER
    in_ending: bool = False
    has_jumped: bool = False


def playback_order(
    repeat_marks: Sequence[RepeatMarks], *, jump_marks: Sequence[JumpMarks] | None = None
) -> tuple[int, ...]:
    """Return the measure indexes in the order they are played.

    A repeat goes back to its start sign, or to the end of the repeat before. A plain repeat is
    played twice. With endings, the music is repeated once for every ending number.

    A D.C. or D.S. is taken once, after the repeats of its measure. From then on repeats are not
    taken again, endings that lead back are left out, "To Coda" goes to the coda and "Fine"
    ends the piece. A D.S. without a segno and a coda that does not lie ahead are ignored, so
    that no marking can loop.

    Args:
        repeat_marks: The repeat marks of each measure, in written order.
        jump_marks: The jump marks of each measure, or None if there are none.
    """
    jumps = jump_marks or (NO_JUMP_MARKS,) * len(repeat_marks)
    returning_endings = _returning_ending_indexes(repeat_marks)
    playback = _Playback()
    order: list[int] = []
    while playback.index < len(repeat_marks):
        if playback.has_jumped:
            if playback.index in returning_endings:
                playback.index += 1
                continue
            order.append(playback.index)
            if jumps[playback.index].ends_at_fine:
                break
            _go_on_after_jump(playback=playback, jumps=jumps)
            continue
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
        _move_on_or_jump(playback=playback, marks=marks, jumps=jumps)
    return tuple(order)


def _returning_ending_indexes(repeat_marks: Sequence[RepeatMarks]) -> frozenset[int]:
    """The measures of endings that end with a repeat sign, so are not played after a jump."""
    returning: set[int] = set()
    bracket: list[int] = []
    for index, marks in enumerate(repeat_marks):
        if not marks.ending_numbers:
            bracket = []
            continue
        if bracket and repeat_marks[bracket[-1]].ending_numbers != marks.ending_numbers:
            bracket = []
        bracket.append(index)
        if marks.ends_repeat:
            returning.update(bracket)
    return frozenset(returning)


def _move_on_or_jump(
    *, playback: _Playback, marks: RepeatMarks, jumps: Sequence[JumpMarks]
) -> None:
    """Take the repeat if one is due, otherwise the D.C. or D.S. of the measure."""
    index = playback.index
    _move_on(playback=playback, marks=marks)
    instruction = jumps[index].jump
    if playback.index <= index or instruction is None:
        return
    target = _jump_target(instruction=instruction, jumps=jumps[: index + 1])
    if target is not None:
        playback.index = target
        playback.has_jumped = True


def _jump_target(*, instruction: JumpInstruction, jumps: Sequence[JumpMarks]) -> int | None:
    """Where the instruction goes back to; None for a D.S. without a segno before it."""
    if instruction not in DAL_SEGNO_INSTRUCTIONS:
        return 0
    return next((index for index, marks in enumerate(jumps) if marks.has_segno), None)


def _go_on_after_jump(*, playback: _Playback, jumps: Sequence[JumpMarks]) -> None:
    if jumps[playback.index].leaves_for_coda:
        coda_index = next(
            (index for index in range(playback.index + 1, len(jumps)) if jumps[index].starts_coda),
            None,
        )
        if coda_index is not None:
            playback.index = coda_index
            return
    playback.index += 1


def _leaves_the_endings(*, playback: _Playback, marks: RepeatMarks) -> bool:
    return playback.in_ending and not marks.ending_numbers


def _is_skipped(*, playback: _Playback, marks: RepeatMarks) -> bool:
    """Whether the measure belongs to an ending of another pass.

    An ending with no first ending or repeat before it, likely a misread number, is played, so
    that no music is lost.
    """
    if not marks.ending_numbers or playback.pass_number in marks.ending_numbers:
        return False
    return playback.pass_number > FIRST_ENDING_NUMBER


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
