"""The whole piece, moved up or down."""

from dataclasses import replace

from app.domain.score.basics.signatures import KeySignature
from app.domain.score.derived.moved_part import NO_SHARPS_OR_FLATS, part_moved_by
from app.domain.score.instruments.transposition import Interval
from app.domain.score.model.score import Score

LARGEST_TRANSPOSITION = 6
"""Semitones up or down; six each way reaches every key."""

_LETTERS_PER_OCTAVE = 7
_SEMITONES_PER_OCTAVE = 12


def transposed_score(*, score: Score, semitones: int) -> Score:
    """Every part moves by the same number of semitones, spelled so that its keys stay readable.

    Args:
        score: The piece as stored.
        semitones: Up (positive) or down (negative). 0 gives the score as it is.

    Returns:
        The transposed piece. Element ids stay, so it can be marked and played like the stored one.
    """
    if semitones == 0:
        return score
    usual_letters = round(semitones * _LETTERS_PER_OCTAVE / _SEMITONES_PER_OCTAVE)
    interval = Interval(diatonic_steps=usual_letters, semitones=semitones)
    parts = tuple(part_moved_by(part=part, interval=interval) for part in score.parts)
    return replace(score, parts=parts)


def key_of_score(score: Score) -> KeySignature:
    """The key the piece starts in, as its top part writes it; C if none is printed."""
    first_key = score.parts[0].measures[0].printed_key_signature
    return NO_SHARPS_OR_FLATS if first_key is None else first_key
