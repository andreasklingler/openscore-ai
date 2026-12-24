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
