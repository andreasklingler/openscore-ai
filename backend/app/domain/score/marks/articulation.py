"""Marks written on a single note, such as a staccato dot."""

from enum import StrEnum


class Articulation(StrEnum):
    """A mark on a note that says how to sing or play it."""

    ACCENT = "accent"
    STACCATO = "staccato"
    TENUTO = "tenuto"
    MARCATO = "marcato"
    FERMATA = "fermata"
    BREATH_MARK = "breath_mark"


def can_stand_on_a_rest(articulations: tuple[Articulation, ...]) -> bool:
    """A rest can only be held with a fermata."""
    return set(articulations) <= {Articulation.FERMATA}
