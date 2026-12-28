"""Run every harmony check on a score. They need no AI call."""

from collections import defaultdict
from itertools import chain

from app.domain.review.harmony.clashes import find_chord_clashes
from app.domain.review.harmony.doubled_lines import find_doubling_differences
from app.domain.review.harmony.findings import HarmonyFinding
from app.domain.review.harmony.melody import find_augmented_intervals, find_notes_that_stick_out
from app.domain.review.harmony.note_lines import SoundingNote, sounding_notes
from app.domain.review.harmony.repeated_figures import find_figure_differences
from app.domain.review.harmony.single_notes import find_lone_accidentals, find_unusual_leaps
from app.domain.score.model.score import Score

_MEASURE_CHECKS = (
    find_chord_clashes,
    find_doubling_differences,
    find_lone_accidentals,
    find_unusual_leaps,
    find_augmented_intervals,
    find_notes_that_stick_out,
)


def find_harmony_findings(score: Score) -> tuple[HarmonyFinding, ...]:
    """Find every doubtful note, once per kind, in measure order."""
    notes = sounding_notes(score)
    notes_by_measure: defaultdict[int, list[SoundingNote]] = defaultdict(list)
    for note in notes:
        notes_by_measure[note.measure_index].append(note)
    findings: list[HarmonyFinding] = []
    for measure_index in sorted(notes_by_measure):
        findings.extend(_findings_in_measure(notes_by_measure[measure_index]))
    findings.extend(find_figure_differences(notes))
    in_measure_order = sorted(findings, key=lambda finding: finding.measure_index)
    return tuple(dict.fromkeys(in_measure_order))


def _findings_in_measure(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """What every check that looks at one measure finds there."""
    return list(chain.from_iterable(check(notes) for check in _MEASURE_CHECKS))
