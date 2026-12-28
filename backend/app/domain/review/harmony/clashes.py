"""Find the notes that clash with what sounds at the same moment.

A note is reported when the sounding notes make no chord, but would without it. Notes that
music commonly puts outside the chord are left alone: passing and neighbour notes, and prepared
notes held over a new chord that then move by step.
"""

from fractions import Fraction

from app.domain.review.harmony.chords import fits_a_chord, has_a_semitone
from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.harmony.note_lines import SoundingNote
from app.domain.review.harmony.pitches import is_step, pitch_class
from app.domain.score.basics.pitch import semitones_above_c0


def find_chord_clashes(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """Find the clashing notes among the notes that start in one measure."""
    findings: list[HarmonyFinding] = []
    for offset in sorted({note.start for note in notes}):
        sounding = _sounding_at(notes=notes, offset=offset)
        suspects = _suspects(sounding)
        # One note that music commonly puts outside the chord explains the whole moment.
        if any(_is_usual_outside_a_chord(note=note, offset=offset) for note in suspects):
            continue
        findings.extend(
            HarmonyFinding(
                element_id=suspect.element_id,
                measure_index=suspect.measure_index,
                kind=HarmonyFindingKind.OUTSIDE_CHORD,
            )
            for suspect in suspects
        )
    return findings


def _sounding_at(*, notes: list[SoundingNote], offset: Fraction) -> list[SoundingNote]:
    return [note for note in notes if note.start <= offset < note.end]


def _suspects(sounding: list[SoundingNote]) -> list[SoundingNote]:
    """The notes whose removal leaves a chord, of the pitch classes the fewest notes hold."""
    pitch_classes = frozenset(pitch_class(note.pitch) for note in sounding)
    if len(pitch_classes) == 1 or fits_a_chord(pitch_classes):
        return []
    holders = {
        removed_class: [note for note in sounding if pitch_class(note.pitch) == removed_class]
        for removed_class in _removable(pitch_classes)
    }
    if not holders:
        return []
    fewest = min(len(notes) for notes in holders.values())
    suspects: list[SoundingNote] = []
    for notes in holders.values():
        if len(notes) == fewest:
            suspects.extend(notes)
    return suspects


def _removable(pitch_classes: frozenset[int]) -> list[int]:
    """The pitch classes without which the rest makes a chord.

    Where some leave a chord without any semitone in it, only those count: a major seventh
    chord is rarer than a triad.
    """
    removable = [
        removed_class
        for removed_class in sorted(pitch_classes)
        if fits_a_chord(pitch_classes - {removed_class})
    ]
    without_semitones = [
        removed_class
        for removed_class in removable
        if not has_a_semitone(pitch_classes - {removed_class})
    ]
    return without_semitones or removable


def _is_usual_outside_a_chord(*, note: SoundingNote, offset: Fraction) -> bool:
    if note.next_pitch is None or not is_step(first=note.pitch, second=note.next_pitch):
        return False
    is_held_over = note.start < offset
    if is_held_over or note.previous_pitch is None:
        return is_held_over
    is_prepared = semitones_above_c0(note.previous_pitch) == semitones_above_c0(note.pitch)
    return is_prepared or is_step(first=note.previous_pitch, second=note.pitch)
