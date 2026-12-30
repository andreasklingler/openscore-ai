"""Find the passages that two voices sing alike, and the passages that are repeated.

Twin passages are bars in a row that match each other: every two notes that stand for each
other have the same letter name or neighbouring ones, and most have the same. The notes where
they differ are where one of the two was likely read one step off.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from app.domain.review.harmony.note_lines import SoundingNote, VoiceLineId
from app.domain.review.harmony.pitches import letter_position

FEWEST_NOTES_OF_A_PASSAGE = 8
"""Shorter passages are alike too often by chance."""

FEWEST_BARS_OF_A_PASSAGE = 2

SMALLEST_SHARE_OF_EQUAL_NOTES = Fraction(3, 5)

_SMALLEST_SHARE_OF_FITTING_NOTES = Fraction(2, 3)
"""In a repeat, a bar still belongs when a few lines of it are set differently."""

_LETTERS_PER_OCTAVE = 7

type NotePair = tuple[SoundingNote, SoundingNote]
type _Rhythm = tuple[tuple[Fraction, Fraction], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Bar:
    """The single notes of one voice line in one bar, in time order."""

    notes: tuple[SoundingNote, ...]
    rhythm: _Rhythm


type _Line = dict[int, _Bar]
"""The bars of one voice line by measure index."""


def steps_between(*, first: SoundingNote, second: SoundingNote) -> int:
    """How many letter names `second` lies above `first`, octaves aside: -3 to 3."""
    distance = letter_position(second.pitch) - letter_position(first.pitch)
    half_octave = _LETTERS_PER_OCTAVE // 2
    return (distance + half_octave) % _LETTERS_PER_OCTAVE - half_octave


def twin_note_pairs(notes: tuple[SoundingNote, ...]) -> Iterator[NotePair]:
    """Every two notes that stand for each other in a twin passage."""
    lines = _lines_of(notes)
    yield from _pairs_of_voices(lines)
    yield from _pairs_of_repeats(lines)


def _lines_of(notes: tuple[SoundingNote, ...]) -> dict[VoiceLineId, _Line]:
    """The notes by voice line and bar; bars with a chord in the line are left out."""
    notes_by_bar: defaultdict[tuple[VoiceLineId, int], list[SoundingNote]] = defaultdict(list)
    for note in notes:
        notes_by_bar[note.line, note.measure_index].append(note)
    lines: defaultdict[VoiceLineId, _Line] = defaultdict(dict)
    for (line, measure_index), bar_notes in notes_by_bar.items():
        starts = {note.start for note in bar_notes}
        has_chord = len(starts) < len(bar_notes)
        if not has_chord:
            in_time_order = sorted(bar_notes, key=lambda note: note.start)
            rhythm = tuple((note.start, note.end) for note in in_time_order)
            lines[line][measure_index] = _Bar(notes=tuple(in_time_order), rhythm=rhythm)
    return dict(lines)


def _pairs_of_voices(lines: dict[VoiceLineId, _Line]) -> Iterator[NotePair]:
    """Two voices singing the same melody, bar by bar."""
    for first_line, second_line in combinations(sorted(lines), 2):
        first, second = lines[first_line], lines[second_line]
        bars = {
            measure_index: _matching_pairs([(first[measure_index], second[measure_index])])
            for measure_index in first.keys() & second.keys()
        }
        yield from _pairs_of_passages(bars)


def _pairs_of_repeats(lines: dict[VoiceLineId, _Line]) -> Iterator[NotePair]:
    """A passage that comes again later, all voices together."""
    measure_indexes = {measure_index for line in lines.values() for measure_index in line}
    last_measure_index = max(measure_indexes, default=0)
    for bars_later in range(1, last_measure_index + 1):
        bars: dict[int, list[NotePair]] = {}
        for measure_index in measure_indexes:
            both = [
                (line[measure_index], line[measure_index + bars_later])
                for line in lines.values()
                if measure_index in line and measure_index + bars_later in line
            ]
            bars[measure_index] = _matching_pairs(both)
        yield from _pairs_of_passages(bars)


def _matching_pairs(bars_to_compare: list[tuple[_Bar, _Bar]]) -> list[NotePair]:
    """The note pairs of one bar that fit each other; empty if the bar does not match.

    Only bars of the same rhythm are compared. Lines with a note two or more steps apart are
    left out, and the bar does not match when those hold too many of the notes.
    """
    compared_count = 0
    fitting: list[NotePair] = []
    for first, second in bars_to_compare:
        if first.rhythm != second.rhythm:
            continue
        pairs = list(zip(first.notes, second.notes, strict=True))
        compared_count += len(pairs)
        is_within_one_step = all(
            abs(steps_between(first=one, second=other)) <= 1 for one, other in pairs
        )
        if is_within_one_step:
            fitting.extend(pairs)
    is_matching = len(fitting) >= compared_count * _SMALLEST_SHARE_OF_FITTING_NOTES
    return fitting if is_matching else []


def _pairs_of_passages(bars: dict[int, list[NotePair]]) -> Iterator[NotePair]:
    """The pairs of every run of matching bars that is long and alike enough."""
    for passage in _runs_of_matching_bars(bars):
        pairs = [pair for bar_pairs in passage for pair in bar_pairs]
        equal_count = sum(steps_between(first=one, second=other) == 0 for one, other in pairs)
        is_long_enough = (
            len(passage) >= FEWEST_BARS_OF_A_PASSAGE and len(pairs) >= FEWEST_NOTES_OF_A_PASSAGE
        )
        if is_long_enough and equal_count >= len(pairs) * SMALLEST_SHARE_OF_EQUAL_NOTES:
            yield from pairs


def _runs_of_matching_bars(bars: dict[int, list[NotePair]]) -> Iterator[list[list[NotePair]]]:
    """Matching bars that follow each other; a bar without pairs or a missing bar ends a run."""
    run: list[list[NotePair]] = []
    previous_measure_index: int | None = None
    for measure_index in sorted(bars):
        pairs = bars[measure_index]
        is_next_bar = previous_measure_index == measure_index - 1
        continues_run = bool(pairs) and is_next_bar
        if run and not continues_run:
            yield run
            run = []
        if pairs:
            run.append(pairs)
        previous_measure_index = measure_index
    if run:
        yield run
