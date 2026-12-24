"""Find notes that are doubtful for their own key or line: a lone accidental or a wild leap."""

from collections import Counter

from app.domain.review.harmony.chords import (
    PITCH_CLASSES_PER_OCTAVE,
)
from app.domain.review.harmony.findings import (
    HarmonyFinding,
    HarmonyFindingKind,
)
from app.domain.review.harmony.note_lines import (
    SoundingNote,
)
from app.domain.review.harmony.pitches import (
    pitch_class,
)
from app.domain.score.basics.pitch import (
    Step,
    semitones_above_c0,
)

_SEVENTH_LEAPS = frozenset({10, 11})
_SHARPENED_IN_ORDER = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)


def find_lone_accidentals(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """Among the notes of one measure, those outside the key that no other line has."""
    lines_of_pitch_class = Counter(
        held_class for held_class, _ in {(pitch_class(note.pitch), note.line) for note in notes}
    )
    return [
        _finding(note=note, kind=HarmonyFindingKind.OUTSIDE_KEY)
        for note in notes
        if _is_outside_key(note) and lines_of_pitch_class[pitch_class(note.pitch)] == 1
    ]


def find_unusual_leaps(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """The notes reached by a seventh or by more than an octave."""
    return [
        _finding(note=note, kind=HarmonyFindingKind.UNUSUAL_LEAP)
        for note in notes
        if _is_reached_by_unusual_leap(note)
    ]


def _is_outside_key(note: SoundingNote) -> bool:
    if note.key_fifths is None:
        return False
    return note.pitch.alteration != alteration_in_key(step=note.pitch.step, fifths=note.key_fifths)


def alteration_in_key(*, step: Step, fifths: int) -> int:
    """What the key signature does to a step, also past seven sharps or flats."""
    position = _SHARPENED_IN_ORDER.index(step)
    return (fifths - position + len(_SHARPENED_IN_ORDER) - 1) // len(_SHARPENED_IN_ORDER)


def _is_reached_by_unusual_leap(note: SoundingNote) -> bool:
    if note.previous_pitch is None:
        return False
    leap = abs(semitones_above_c0(note.pitch) - semitones_above_c0(note.previous_pitch))
    return leap in _SEVENTH_LEAPS or leap > PITCH_CLASSES_PER_OCTAVE


def _finding(*, note: SoundingNote, kind: HarmonyFindingKind) -> HarmonyFinding:
    return HarmonyFinding(element_id=note.element_id, measure_index=note.measure_index, kind=kind)
