"""Find the one note by which a bar differs from a repetition of it in the same line."""

from collections import defaultdict
from fractions import Fraction
from itertools import combinations

from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.harmony.note_lines import SoundingNote, VoiceLineId
from app.domain.review.harmony.pitches import is_step
from app.domain.score.basics.pitch import Pitch

_FEWEST_NOTES_OF_A_FIGURE = 4
"""Shorter bars are alike too often to say that one repeats the other."""

type _Rhythm = tuple[tuple[Fraction, Fraction], ...]
type _Bar = tuple[SoundingNote, ...]


def find_figure_differences(notes: tuple[SoundingNote, ...]) -> list[HarmonyFinding]:
    """Compare the bars of each voice line that have the same rhythm.

    A note is reported when another bar is the same except that it has the note a step away.
    Of the two bars, the one whose notes occur less often holds the suspect; with a tie both
    notes are reported.
    """
    findings: list[HarmonyFinding] = []
    for bars in _bars_by_line_and_rhythm(notes).values():
        findings.extend(_differences(bars))
    return findings


def _bars_by_line_and_rhythm(
    notes: tuple[SoundingNote, ...],
) -> dict[tuple[VoiceLineId, _Rhythm], list[_Bar]]:
    """The bars long enough to be a figure; bars with a chord in the line are left out."""
    notes_by_bar: defaultdict[tuple[VoiceLineId, int], list[SoundingNote]] = defaultdict(list)
    for note in notes:
        notes_by_bar[note.line, note.measure_index].append(note)
    bars: defaultdict[tuple[VoiceLineId, _Rhythm], list[_Bar]] = defaultdict(list)
    for (line, _), bar_notes in notes_by_bar.items():
        rhythm = tuple((note.start, note.end) for note in bar_notes)
        starts = {note.start for note in bar_notes}
        if len(rhythm) >= _FEWEST_NOTES_OF_A_FIGURE and len(starts) == len(rhythm):
            bars[line, rhythm].append(tuple(bar_notes))
    return dict(bars)


def _differences(bars: list[_Bar]) -> list[HarmonyFinding]:
    bars_by_pitches: defaultdict[tuple[Pitch, ...], list[_Bar]] = defaultdict(list)
    for bar in bars:
        bars_by_pitches[tuple(note.pitch for note in bar)].append(bar)
    findings: list[HarmonyFinding] = []
    for first, second in combinations(bars_by_pitches, 2):
        differing = [
            index
            for index, pitches in enumerate(zip(first, second, strict=True))
            if pitches[0] != pitches[1]
        ]
        if len(differing) != 1 or not is_step(
            first=first[differing[0]], second=second[differing[0]]
        ):
            continue
        suspect_bars = _rarer_bars(bars_by_pitches[first], bars_by_pitches[second])
        findings.extend(_finding(bar[differing[0]]) for bar in suspect_bars)
    return findings


def _rarer_bars(first_bars: list[_Bar], second_bars: list[_Bar]) -> list[_Bar]:
    """The bars of the reading that occurs less often; both when they are as frequent."""
    fewest = min(len(first_bars), len(second_bars))
    rarer: list[_Bar] = []
    for alike in (first_bars, second_bars):
        if len(alike) == fewest:
            rarer.extend(alike)
    return rarer


def _finding(note: SoundingNote) -> HarmonyFinding:
    return HarmonyFinding(
        element_id=note.element_id,
        measure_index=note.measure_index,
        kind=HarmonyFindingKind.FIGURE_DIFFERS,
    )
