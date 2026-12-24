"""D.C., D.S., Fine, segno and coda in the MusicXML export."""

# music21's `Stream.insert` has a partly untyped signature, as in `music21_export.py`.
# pyright: reportUnknownMemberType=false

from collections.abc import Sequence
from typing import assert_never

from music21 import expressions as music21_expressions
from music21 import repeat as music21_repeat
from music21 import stream as music21_stream

from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from app.domain.score.model.measure import (
    Measure,
)


def add_jumps(*, music21_staff: music21_stream.Part, measures: Sequence[Measure]) -> None:
    """Put the jump signs and instructions of the measures on a written staff.

    Signs stand at the start of their measure, instructions at its end.

    Args:
        music21_staff: The staff, holding one filled music21 measure per measure, in order.
        measures: The measures of the part.
    """
    music21_measures = music21_staff.getElementsByClass(music21_stream.Measure)
    for measure, music21_measure in zip(measures, music21_measures, strict=True):
        marks = measure.jump_marks
        if marks.has_segno:
            music21_measure.insert(0, music21_repeat.Segno())
        if marks.starts_coda:
            music21_measure.insert(0, music21_repeat.Coda())
        end_offset = music21_measure.highestTime
        for text in _end_texts(marks):
            words = music21_expressions.TextExpression(text)
            # As for tempo words in `music21_marks.py`: music21 types the attribute as `None`.
            words.placement = "above"  # pyright: ignore[reportAttributeAccessIssue]
            music21_measure.insert(end_offset, words)


def _end_texts(marks: JumpMarks) -> list[str]:
    """The words above the end of a measure."""
    texts: list[str] = []
    if marks.leaves_for_coda:
        texts.append("To Coda")
    if marks.ends_at_fine:
        texts.append("Fine")
    if marks.jump is not None:
        texts.append(_text_of(marks.jump))
    return texts


def _text_of(instruction: JumpInstruction) -> str:
    """The instruction as sheets print it."""
    match instruction:
        case JumpInstruction.DA_CAPO:
            return "D.C."
        case JumpInstruction.DA_CAPO_AL_FINE:
            return "D.C. al Fine"
        case JumpInstruction.DA_CAPO_AL_CODA:
            return "D.C. al Coda"
        case JumpInstruction.DAL_SEGNO:
            return "D.S."
        case JumpInstruction.DAL_SEGNO_AL_FINE:
            return "D.S. al Fine"
        case JumpInstruction.DAL_SEGNO_AL_CODA:
            return "D.S. al Coda"
        case _:
            assert_never(instruction)
