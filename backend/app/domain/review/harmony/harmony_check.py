"""Run every harmony check on a score. They need no AI call."""

from collections import defaultdict

from app.domain.review.harmony.clashes import find_chord_clashes
from app.domain.review.harmony.doubled_lines import find_doubling_differences
from app.domain.review.harmony.findings import HarmonyFinding
from app.domain.review.harmony.note_lines import SoundingNote, sounding_notes
from app.domain.review.harmony.single_notes import find_lone_accidentals, find_unusual_leaps
from app.domain.score.score import Score

_MEASURE_CHECKS = (
    find_chord_clashes,
    find_doubling_differences,
    find_lone_accidentals,
    find_unusual_leaps,
)


def find_harmony_findings(score: Score) -> tuple[HarmonyFinding, ...]:
    """Find every doubtful note, once per kind, in measure order."""
    notes_by_measure: defaultdict[int, list[SoundingNote]] = defaultdict(list)
    for note in sounding_notes(score):
        notes_by_measure[note.measure_index].append(note)
    findings = [
        finding
        for measure_index in sorted(notes_by_measure)
        for check in _MEASURE_CHECKS
        for finding in check(notes_by_measure[measure_index])
    ]
    return tuple(dict.fromkeys(findings))
