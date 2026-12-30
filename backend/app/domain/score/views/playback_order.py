"""The order in which the measures are played, with repeats, endings and jumps taken."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.jumps import (
    AL_CODA_INSTRUCTIONS,
    AL_FINE_INSTRUCTIONS,
    DAL_SEGNO_INSTRUCTIONS,
    NO_JUMP_MARKS,
    JumpInstruction,
    JumpMarks,
    combined_jump_marks,
)
from app.domain.score.marks.repeats import FIRST_ENDING_NUMBER, RepeatMarks, combined_repeat_marks
from app.domain.score.model.score import Part, Score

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


def bar_index_of(*, score: Score, measure_id: ElementId) -> int | None:
    """The place of a bar in its part, shared by all parts; None if the score lacks it."""
    for part in score.parts:
        for measure in part.measures:
            if measure.element_id == measure_id:
                return measure.index
    return None


def jump_marks_of_parts(parts: Sequence[Part]) -> tuple[JumpMarks, ...]:
    """The jump marks of each measure index, taken from every part that has them."""
    measures_by_index = zip(*(part.measures for part in parts), strict=True)
    return tuple(
        combined_jump_marks([measure.jump_marks for measure in measures])
        for measures in measures_by_index
    )


@dataclass(kw_only=True)
class _Playback:
    """Where the playing is: the measure, the current repeat and the D.C. or D.S. taken.

    Attributes:
        active_instruction: The D.C. or D.S. taken last, None before the first.
        taken_jumps: The measures whose instruction was taken; each is taken once.
    """

    index: int = 0
    repeat_start_index: int = 0
    pass_number: int = FIRST_ENDING_NUMBER
    in_ending: bool = False
    active_instruction: JumpInstruction | None = None
    taken_jumps: frozenset[int] = frozenset()
    order: list[int] = field(default_factory=list[int])
    has_ended: bool = False


def playback_order(
    repeat_marks: Sequence[RepeatMarks], *, jump_marks: Sequence[JumpMarks] = ()
) -> tuple[int, ...]:
    """Return the measure indexes in the order they are played.

    A repeat goes back to its start sign, or to the end of the repeat before. A plain repeat is
    played twice. With endings, the music is repeated once for every ending number.

    Each D.C. or D.S. is taken once, after the repeats of its measure; one in an ending that
    leads back is never reached. A D.S. goes to the segno before it. After a jump repeats are
    not taken again, endings that lead back are left out, "To Coda" goes to the coda (not after
    "al Fine") and "Fine" ends the piece (not after "al Coda"). A D.S. without a segno and a
    coda that does not lie ahead are ignored, so that no marking can loop.

    Args:
        repeat_marks: The repeat marks of each measure, in written order.
        jump_marks: The jump marks of each measure, empty if there are none.
    """
    piece_marks = _PieceMarks(
        repeat_marks=repeat_marks,
        jump_marks=jump_marks or (NO_JUMP_MARKS,) * len(repeat_marks),
        returning_endings=_returning_ending_indexes(repeat_marks),
    )
    playback = _Playback()
    while playback.index < len(repeat_marks) and not playback.has_ended:
        if playback.active_instruction is None:
            _play_as_written(playback=playback, piece_marks=piece_marks)
        else:
            _play_after_jump(playback=playback, piece_marks=piece_marks)
    return tuple(playback.order)


@dataclass(frozen=True, slots=True, kw_only=True)
class _PieceMarks:
    """The repeat and jump marks of the piece, one entry per measure."""

    repeat_marks: Sequence[RepeatMarks]
    jump_marks: Sequence[JumpMarks]
    returning_endings: frozenset[int]


def _play_as_written(*, playback: _Playback, piece_marks: _PieceMarks) -> None:
    """Before any D.C. or D.S.: repeats and endings are taken."""
    marks = piece_marks.repeat_marks[playback.index]
    if _leaves_the_endings(playback=playback, marks=marks):
        _start_section(playback)
    if marks.starts_repeat and playback.index != playback.repeat_start_index:
        _start_section(playback)
    if _is_skipped(playback=playback, marks=marks):
        playback.in_ending = True
        playback.index += 1
        return
    playback.in_ending = bool(marks.ending_numbers)
    playback.order.append(playback.index)
    _move_on_or_jump(playback=playback, marks=marks, jumps=piece_marks.jump_marks)


def _play_after_jump(*, playback: _Playback, piece_marks: _PieceMarks) -> None:
    """After a D.C. or D.S.: no repeats, and no endings that lead back."""
    if playback.index in piece_marks.returning_endings:
        playback.index += 1
        return
    playback.order.append(playback.index)
    if _ends_the_piece(playback=playback, marks=piece_marks.jump_marks[playback.index]):
        playback.has_ended = True
    elif not _take_jump(playback=playback, jumps=piece_marks.jump_marks):
        _go_on_after_jump(playback=playback, jumps=piece_marks.jump_marks)


def _returning_ending_indexes(repeat_marks: Sequence[RepeatMarks]) -> frozenset[int]:
    """The measures of endings that lead back to another ending, so are not played after a jump.

    A lone ending with a repeat sign, likely a misread, is played, so that no music is lost.
    """
    returning: set[int] = set()
    bracket: list[int] = []
    for index, marks in enumerate(repeat_marks):
        if not marks.ending_numbers:
            bracket = []
            continue
        if bracket and repeat_marks[bracket[-1]].ending_numbers != marks.ending_numbers:
            bracket = []
        bracket.append(index)
        next_marks = repeat_marks[index + 1] if index + 1 < len(repeat_marks) else None
        if marks.ends_repeat and next_marks is not None and next_marks.ending_numbers:
            returning.update(bracket)
    return frozenset(returning)


def _move_on_or_jump(
    *, playback: _Playback, marks: RepeatMarks, jumps: Sequence[JumpMarks]
) -> None:
    """Take the repeat if one is due, otherwise the D.C. or D.S. of the measure."""
    index = playback.index
    _move_on(playback=playback, marks=marks)
    if playback.index > index:
        playback.index = index
        if not _take_jump(playback=playback, jumps=jumps):
            playback.index = index + 1


def _take_jump(*, playback: _Playback, jumps: Sequence[JumpMarks]) -> bool:
    """Go where the D.C. or D.S. of the current measure says, unless it was taken before."""
    index = playback.index
    instruction = jumps[index].jump
    if instruction is None or index in playback.taken_jumps:
        return False
    target = jump_target(instruction=instruction, jumps=jumps[: index + 1])
    if target is None:
        return False
    playback.index = target
    playback.active_instruction = instruction
    playback.taken_jumps = playback.taken_jumps | {index}
    return True


def jump_target(*, instruction: JumpInstruction, jumps: Sequence[JumpMarks]) -> int | None:
    """Where an instruction goes back to; None for a D.S. without a segno before it.

    Args:
        instruction: The D.C. or D.S.
        jumps: The jump marks up to and including the measure of the instruction.
    """
    if instruction not in DAL_SEGNO_INSTRUCTIONS:
        return 0
    return next((index for index in reversed(range(len(jumps))) if jumps[index].has_segno), None)


def _ends_the_piece(*, playback: _Playback, marks: JumpMarks) -> bool:
    return marks.ends_at_fine and playback.active_instruction not in AL_CODA_INSTRUCTIONS


def _go_on_after_jump(*, playback: _Playback, jumps: Sequence[JumpMarks]) -> None:
    leaves = jumps[playback.index].leaves_for_coda
    if leaves and playback.active_instruction not in AL_FINE_INSTRUCTIONS:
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
