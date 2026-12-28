"""Find notes that make their own line awkward to sing."""

from app.domain.review.harmony.chords import fits_a_chord
from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.harmony.note_lines import SoundingNote
from app.domain.review.harmony.pitches import letter_position, pitch_class
from app.domain.review.harmony.single_notes import alteration_in_key
from app.domain.score.basics.pitch import ALLOWED_OCTAVES, Pitch, Step, semitones_above_c0

_AUGMENTED_INTERVALS = frozenset({(1, 3), (3, 6), (4, 8)})
"""Augmented second, fourth and fifth, as (letter names apart, semitones apart)."""

_SMALLEST_LEAP = 2
"""Letter names apart: a third."""

_FEWEST_OTHER_PITCH_CLASSES = 2
"""With fewer other notes sounding, any note "fits the chord"."""

_STEPS = tuple(Step)


def find_augmented_intervals(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """The notes reached by an augmented interval."""
    return [
        _finding(note=note, kind=HarmonyFindingKind.AUGMENTED_INTERVAL)
        for note in notes
        if _is_reached_by_augmented_interval(note)
    ]


def find_notes_that_stick_out(notes: list[SoundingNote]) -> list[HarmonyFinding]:
    """The notes of one measure that look like a smooth line read one step off."""
    return [
        _finding(note=note, kind=HarmonyFindingKind.STICKS_OUT)
        for note in notes
        if any(
            _fits_the_moment(pitch=smoother, note=note, notes=notes)
            for smoother in _smoother_neighbours(note)
        )
    ]


def _is_reached_by_augmented_interval(note: SoundingNote) -> bool:
    if note.previous_pitch is None:
        return False
    letters = letter_position(note.pitch) - letter_position(note.previous_pitch)
    semitones = semitones_above_c0(note.pitch) - semitones_above_c0(note.previous_pitch)
    # A negative product would be a diminished interval written the other way round.
    return letters * semitones > 0 and (abs(letters), abs(semitones)) in _AUGMENTED_INTERVALS


def _smoother_neighbours(note: SoundingNote) -> list[Pitch]:
    """The notes a step away that would turn a jump there and back into a step."""
    if note.previous_pitch is None or note.next_pitch is None:
        return []
    position = letter_position(note.pitch)
    before = letter_position(note.previous_pitch)
    after = letter_position(note.next_pitch)
    is_above_both = position - max(before, after) >= _SMALLEST_LEAP
    is_below_both = min(before, after) - position >= _SMALLEST_LEAP
    if not (is_above_both or is_below_both):
        return []
    neighbour_position = position - 1 if is_above_both else position + 1
    if min(abs(neighbour_position - before), abs(neighbour_position - after)) >= _SMALLEST_LEAP:
        return []
    octave, step_index = divmod(neighbour_position, len(_STEPS))
    if octave not in ALLOWED_OCTAVES:
        return []
    step = _STEPS[step_index]
    fifths = 0 if note.key_fifths is None else note.key_fifths
    alteration = alteration_in_key(step=step, fifths=fifths)
    return [Pitch(step=step, alteration=alteration, octave=octave)]


def _fits_the_moment(*, pitch: Pitch, note: SoundingNote, notes: list[SoundingNote]) -> bool:
    other_classes = frozenset(
        pitch_class(other.pitch) for other in notes if _sounds_along(other=other, note=note)
    )
    if len(other_classes) < _FEWEST_OTHER_PITCH_CLASSES:
        return False
    return fits_a_chord(other_classes | {pitch_class(pitch)})


def _sounds_along(*, other: SoundingNote, note: SoundingNote) -> bool:
    """Whether a note of another line sounds when this one starts."""
    return other.line != note.line and other.start <= note.start < other.end


def _finding(*, note: SoundingNote, kind: HarmonyFindingKind) -> HarmonyFinding:
    return HarmonyFinding(element_id=note.element_id, measure_index=note.measure_index, kind=kind)
