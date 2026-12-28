"""Which sets of sounding notes make a chord built in thirds."""

from itertools import combinations

PITCH_CLASSES_PER_OCTAVE = 12

SEMITONE_INTERVALS = frozenset({1, PITCH_CLASSES_PER_OCTAVE - 1})
"""A minor second and a major seventh."""

_CHORD_SHAPES: tuple[tuple[int, ...], ...] = (
    (0, 4, 7),  # major triad
    (0, 3, 7),  # minor triad
    (0, 3, 6),  # diminished triad
    (0, 4, 8),  # augmented triad
    (0, 4, 7, 10),  # dominant seventh
    (0, 4, 7, 11),  # major seventh
    (0, 3, 7, 10),  # minor seventh
    (0, 3, 6, 10),  # half-diminished seventh
    (0, 3, 6, 9),  # diminished seventh
)

_CHORDS: tuple[frozenset[int], ...] = tuple(
    frozenset((root + interval) % PITCH_CLASSES_PER_OCTAVE for interval in shape)
    for shape in _CHORD_SHAPES
    for root in range(PITCH_CLASSES_PER_OCTAVE)
)

_SMALLEST_SET_THAT_NAMES_A_CHORD = 3


def fits_a_chord(pitch_classes: frozenset[int]) -> bool:
    """Whether the pitch classes (0 is C) can all belong to one triad or seventh chord.

    Chords are often incomplete, so a part of a chord fits too. Two notes a semitone apart
    do not: with nothing else sounding, that is a clash and not a seventh chord.
    """
    is_part_of_a_chord = any(pitch_classes <= chord for chord in _CHORDS)
    names_a_chord = len(pitch_classes) >= _SMALLEST_SET_THAT_NAMES_A_CHORD
    is_clash_of_two = not names_a_chord and has_a_semitone(pitch_classes)
    return is_part_of_a_chord and not is_clash_of_two


def has_a_semitone(pitch_classes: frozenset[int]) -> bool:
    """Whether two of the pitch classes lie a semitone apart."""
    return any(
        (first - second) % PITCH_CLASSES_PER_OCTAVE in SEMITONE_INTERVALS
        for first, second in combinations(pitch_classes, 2)
    )
