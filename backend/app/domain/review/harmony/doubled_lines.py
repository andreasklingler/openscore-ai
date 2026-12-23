"""Find the one note where two parts that double each other go apart."""

from collections import defaultdict
from fractions import Fraction
from itertools import combinations

from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.harmony.note_lines import SoundingNote, VoiceLineId
from app.domain.review.harmony.pitches import pitch_class

_FEWEST_SHARED_NOTES = 3
"""With fewer notes, two lines agreeing is no sign that they double each other."""


def find_doubling_differences(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """Compare every two voice lines of one measure, octaves counting as the same note.

    Both notes are reported, because which part was misread is not known.
    """
    lines: defaultdict[VoiceLineId, dict[Fraction, SoundingNote]] = defaultdict(dict)
    for note in notes:
        lines[note.line][note.start] = note
    findings: list[HarmonyFinding] = []
    for first_line, second_line in combinations(sorted(lines), 2):
        first, second = lines[first_line], lines[second_line]
        shared = sorted(first.keys() & second.keys())
        if len(shared) < _FEWEST_SHARED_NOTES:
            continue
        differing = [
            start
            for start in shared
            if pitch_class(first[start].pitch) != pitch_class(second[start].pitch)
        ]
        if len(differing) != 1:
            continue
        findings.extend(
            HarmonyFinding(
                element_id=note.element_id,
                measure_index=note.measure_index,
                kind=HarmonyFindingKind.DOUBLING_DIFFERS,
            )
            for note in (first[differing[0]], second[differing[0]])
        )
    return findings
