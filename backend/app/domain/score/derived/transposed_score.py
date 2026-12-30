"""The whole piece, moved up or down."""

from dataclasses import replace

from app.domain.score.basics.signatures import KeySignature
from app.domain.score.derived.moved_part import NO_SHARPS_OR_FLATS, key_moved_by, part_moved_by
from app.domain.score.instruments.transposition import Interval
from app.domain.score.model.score import Score
from app.domain.score.views.effective_signatures import effective_signatures

LARGEST_TRANSPOSITION = 6
"""Semitones up or down; six each way reaches every key."""

_LETTERS_PER_OCTAVE = 7
_SEMITONES_PER_OCTAVE = 12


def transposed_score(*, score: Score, semitones: int) -> Score:
    """Every part moves by the same interval, chosen so that the keys stay easy to read.

    Args:
        score: The piece as stored.
        semitones: Up (positive) or down (negative). 0 gives the score as it is.

    Returns:
        The transposed piece. Element ids stay, so it can be marked and played like the stored one.
    """
    if semitones == 0:
        return score
    interval = transposing_interval(score=score, semitones=semitones)
    parts = tuple(part_moved_by(part=part, interval=interval) for part in score.parts)
    return replace(score, parts=parts)


def transposing_interval(*, score: Score, semitones: int) -> Interval:
    """The spelling of the move whose keys need the fewest sharps and flats.

    Up one semitone from C can be written as D flat (five flats) or C sharp (seven sharps);
    D flat is chosen.
    """
    usual_letters = round(semitones * _LETTERS_PER_OCTAVE / _SEMITONES_PER_OCTAVE)
    candidates = [
        Interval(diatonic_steps=letters, semitones=semitones)
        for letters in (usual_letters, usual_letters - 1, usual_letters + 1)
    ]
    return min(candidates, key=lambda interval: _most_signs(score=score, interval=interval))


def _most_signs(*, score: Score, interval: Interval) -> int:
    """The most sharps or flats any key of the piece has after the move."""
    keys = [key_of_score(score)]
    for part in score.parts:
        for signatures in effective_signatures(part):
            if signatures.key_signature is not None:
                keys.append(signatures.key_signature)
    return max(abs(key_moved_by(key=key, interval=interval).fifths) for key in keys)


def key_of_score(score: Score) -> KeySignature:
    """The key the piece starts in, as its top part writes it; C if none is printed."""
    first_key = score.parts[0].measures[0].printed_key_signature
    return NO_SHARPS_OR_FLATS if first_key is None else first_key
