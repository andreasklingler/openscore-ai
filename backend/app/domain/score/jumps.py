"""Signs and instructions that make the music jump: D.C., D.S., Fine, segno and coda."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class JumpInstruction(StrEnum):
    """Where an instruction at the end of a measure sends the player, and what it names."""

    DA_CAPO = "da_capo"
    DA_CAPO_AL_FINE = "da_capo_al_fine"
    DA_CAPO_AL_CODA = "da_capo_al_coda"
    DAL_SEGNO = "dal_segno"
    DAL_SEGNO_AL_FINE = "dal_segno_al_fine"
    DAL_SEGNO_AL_CODA = "dal_segno_al_coda"


DAL_SEGNO_INSTRUCTIONS = frozenset(
    {
        JumpInstruction.DAL_SEGNO,
        JumpInstruction.DAL_SEGNO_AL_FINE,
        JumpInstruction.DAL_SEGNO_AL_CODA,
    }
)
"""They go back to the segno; the others go back to the beginning."""

AL_CODA_INSTRUCTIONS = frozenset(
    {JumpInstruction.DA_CAPO_AL_CODA, JumpInstruction.DAL_SEGNO_AL_CODA}
)
"""They end in the coda, so a "Fine" does not stop them."""

AL_FINE_INSTRUCTIONS = frozenset(
    {JumpInstruction.DA_CAPO_AL_FINE, JumpInstruction.DAL_SEGNO_AL_FINE}
)
"""They end at "Fine", so a "To Coda" does not lead them away."""


@dataclass(frozen=True, slots=True, kw_only=True)
class JumpMarks:
    """What a measure says about jumping.

    Fine and "To Coda" only count after a D.C. or D.S. was taken.

    Attributes:
        has_segno: A segno sign stands at the start of the measure.
        starts_coda: The coda, the closing section, starts here.
        leaves_for_coda: "To Coda" stands at the end of the measure.
        ends_at_fine: "Fine" stands at the end of the measure.
        jump: The D.C. or D.S. instruction at the end of the measure, if any.
    """

    has_segno: bool = False
    starts_coda: bool = False
    leaves_for_coda: bool = False
    ends_at_fine: bool = False
    jump: JumpInstruction | None = None


NO_JUMP_MARKS = JumpMarks()


def combined_jump_marks(jump_marks: Sequence[JumpMarks]) -> JumpMarks:
    """What several staves or parts say about one measure: a sign any of them has counts."""
    return JumpMarks(
        has_segno=any(marks.has_segno for marks in jump_marks),
        starts_coda=any(marks.starts_coda for marks in jump_marks),
        leaves_for_coda=any(marks.leaves_for_coda for marks in jump_marks),
        ends_at_fine=any(marks.ends_at_fine for marks in jump_marks),
        jump=next((marks.jump for marks in jump_marks if marks.jump is not None), None),
    )
