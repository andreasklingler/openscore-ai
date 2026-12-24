"""The music21 objects of one part: its measures, notes, rests and chords."""

# music21's `Stream.insert` and `Stream.append` have partly untyped signatures, so pyright
# strict reports every call to them. Andreas accepted music21's typing gaps in the exporter's
# adapter modules (docs/spec/stages/6-export.md). Only that rule is switched off, only here,
# and no music21 object leaves the exporter.
# pyright: reportUnknownMemberType=false

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import assert_never

from music21 import chord as music21_chord
from music21 import clef as music21_clef
from music21 import duration as music21_duration
from music21 import instrument as music21_instrument
from music21 import interval as music21_interval
from music21 import key as music21_key
from music21 import layout as music21_layout
from music21 import meter as music21_meter
from music21 import note as music21_note
from music21 import pitch as music21_pitch
from music21 import stream as music21_stream
from music21 import tie as music21_tie

from app.domain.score.basics.duration import QUARTER_NOTES_PER_WHOLE_NOTE, Duration
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import Lyric
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part
from app.domain.score.views.effective_signatures import (
    effective_signatures,
    signatures_after_measure,
)
from app.domain.score.views.staff_numbers import staff_numbers_of_part
from app.exporters.musicxml.part_staves import (
    directions_on_staff,
    voices_on_staff,
)
from app.exporters.notation.music21_bar_lines import add_closing_bar_lines
from app.exporters.notation.music21_jumps import add_jumps
from app.exporters.notation.music21_marks import (
    add_articulations,
    add_spanners,
    insert_directions,
    music21_clef_of,
)
from app.exporters.notation.music21_repeats import add_repeats
from app.exporters.notation.music21_tuplets import MUSIC21_TYPE_BY_NOTE_VALUE, mark_tuplet_groups
from app.exporters.sound.instrument_sounds import INSTRUMENT_SOUNDS, InstrumentSound
from app.exporters.sound.signatures_for_export import (
    SignaturesForExport,
    signature_changes,
    signatures_for_export,
)
from app.exporters.sound.tie_marks import TieMark, tie_marks_of_part


@dataclass(frozen=True, slots=True, kw_only=True)
class _MeasureToWrite:
    """One measure of a staff with what writing it needs from the rest of its part.

    Attributes:
        measure: The measure itself.
        staff_number: The staff being written; only its voices are written.
        part_staff_numbers: All staves of the part.
        signatures: The signatures in force at the measure, defaults filled in.
        signatures_before: The signatures in force at the measure before, or None at the first
            measure of the part.
        tie_marks: The tie marks of all notes of the part.
    """

    measure: Measure
    staff_number: int
    part_staff_numbers: tuple[int, ...]
    signatures: SignaturesForExport
    signatures_before: SignaturesForExport | None
    tie_marks: Mapping[ElementId, TieMark]


def insert_notation_part(*, music21_score: music21_stream.Score, part: Part) -> None:
    """Add a part to the score: one stream, or one per staff joined by a brace.

    music21 writes joined staves as a single MusicXML part and numbers its voices itself,
    unique within each measure.
    """
    staff_numbers = staff_numbers_of_part(part)
    if len(staff_numbers) == 1:
        music21_part = music21_stream.Part()
        music21_part.id = part.element_id
        _fill_notation_staff(music21_staff=music21_part, part=part, staff_number=staff_numbers[0])
        # Before the repeats: a repeat sign takes the place of a double or final bar line.
        add_closing_bar_lines(music21_staff=music21_part, measures=part.measures)
        add_repeats(music21_staff=music21_part, measures=part.measures)
        add_jumps(music21_staff=music21_part, measures=part.measures)
        add_spanners(music21_staves=(music21_part,), spanners=part.spanners)
        music21_score.insert(0, music21_part)
        return
    music21_staves: list[music21_stream.PartStaff] = []
    for staff_number in staff_numbers:
        music21_staff = music21_stream.PartStaff()
        music21_staff.id = f"{part.element_id}-staff{staff_number}"
        _fill_notation_staff(music21_staff=music21_staff, part=part, staff_number=staff_number)
        # Before the repeats, as above.
        add_closing_bar_lines(music21_staff=music21_staff, measures=part.measures)
        add_repeats(music21_staff=music21_staff, measures=part.measures)
        # Jump signs are printed once, above the top staff.
        if staff_number == staff_numbers[0]:
            add_jumps(music21_staff=music21_staff, measures=part.measures)
        music21_score.insert(0, music21_staff)
        music21_staves.append(music21_staff)
    add_spanners(music21_staves=music21_staves, spanners=part.spanners)
    brace = music21_layout.StaffGroup(music21_staves, symbol="brace", barTogether=True)
    music21_score.insert(0, brace)


def _fill_notation_staff(
    *, music21_staff: music21_stream.Part, part: Part, staff_number: int
) -> None:
    music21_staff.partName = part.name
    instrument_sound = sound_of_instrument(part.instrument)
    has_instrument_data = instrument_sound is not None or part.transposition is not None
    # A part names its instrument once, on its top staff.
    if has_instrument_data and staff_number == FIRST_STAFF_NUMBER:
        instrument_object = _notation_instrument(part=part, instrument_sound=instrument_sound)
        music21_staff.insert(0, instrument_object)
    tie_marks = tie_marks_of_part(part)
    signatures_per_measure = effective_signatures(part)
    signatures_before: SignaturesForExport | None = None
    for measure, signatures_in_force in zip(part.measures, signatures_per_measure, strict=True):
        signatures = signatures_for_export(signatures_in_force, staff_number=staff_number)
        measure_to_write = _MeasureToWrite(
            measure=measure,
            staff_number=staff_number,
            part_staff_numbers=staff_numbers_of_part(part),
            signatures=signatures,
            signatures_before=signatures_before,
            tie_marks=tie_marks,
        )
        music21_staff.append(_notation_measure(measure_to_write))
        # A clef change inside the measure is written there, not again at the next measure.
        signatures_before = signatures_for_export(
            signatures_after_measure(signatures=signatures_in_force, measure=measure),
            staff_number=staff_number,
        )


def _notation_instrument(
    *, part: Part, instrument_sound: InstrumentSound | None
) -> music21_instrument.Instrument:
    """music21 writes this as the part's `score-instrument`, `midi-instrument` and `transpose`."""
    music21_instrument_object = music21_instrument.Instrument()
    if instrument_sound is not None:
        music21_instrument_object.instrumentName = instrument_sound.instrument_name
        music21_instrument_object.midiProgram = instrument_sound.general_midi_program
    if part.transposition is not None:
        music21_instrument_object.transposition = _interval_for_export(part.transposition)
    # Without it, music21 replaces the part's name with an empty one.
    music21_instrument_object.partName = part.name
    return music21_instrument_object


def _interval_for_export(transposition: Transposition) -> music21_interval.Interval:
    # music21 counts intervals from 1 (a unison), negative downwards: a second down is -2.
    steps = transposition.diatonic_steps
    generic_interval = steps + 1 if steps >= 0 else steps - 1
    return music21_interval.intervalFromGenericAndChromatic(
        generic_interval, transposition.semitones
    )


def sound_of_instrument(instrument: Instrument | None) -> InstrumentSound | None:
    """Return the exported name and MIDI sound of an instrument, if one is set."""
    if instrument is None:
        return None
    return INSTRUMENT_SOUNDS.get(instrument)


def _notation_measure(measure_to_write: _MeasureToWrite) -> music21_stream.Measure:
    measure = measure_to_write.measure
    music21_measure = music21_stream.Measure(number=measure.index + 1)
    # One measure element per part is written for all staves; it takes the id of the top one.
    if measure_to_write.staff_number == FIRST_STAFF_NUMBER:
        music21_measure.id = measure.element_id
    for signature_object in _signature_objects_to_write(measure_to_write):
        music21_measure.append(signature_object)
    staff_directions = directions_on_staff(
        directions=measure.directions,
        staff_number=measure_to_write.staff_number,
        part_staff_numbers=measure_to_write.part_staff_numbers,
    )
    insert_directions(music21_measure=music21_measure, directions=staff_directions)
    voices = voices_on_staff(measure=measure, staff_number=measure_to_write.staff_number)
    for voice in voices:
        music21_voice = music21_stream.Voice()
        music21_voice.id = str(voice.voice_number)
        notation_events = [
            _notation_event(event=event, measure_to_write=measure_to_write)
            for event in voice.events
        ]
        mark_tuplet_groups(notation_events=notation_events, events=voice.events)
        for notation_event in notation_events:
            music21_voice.append(notation_event)
        music21_measure.insert(0, music21_voice)
    return music21_measure


def _signature_objects_to_write(
    measure_to_write: _MeasureToWrite,
) -> list[music21_clef.Clef | music21_key.KeySignature | music21_meter.TimeSignature]:
    """The first measure gets all signatures in force (or defaults); others only changes."""
    changes = signature_changes(
        signatures=measure_to_write.signatures,
        signatures_before=measure_to_write.signatures_before,
    )
    objects: list[music21_clef.Clef | music21_key.KeySignature | music21_meter.TimeSignature] = []
    if changes.clef is not None:
        objects.append(music21_clef_of(changes.clef))
    if changes.key_signature is not None:
        objects.append(music21_key.KeySignature(changes.key_signature.fifths))
    if changes.time_signature is not None:
        time_signature = changes.time_signature
        objects.append(
            music21_meter.TimeSignature(f"{time_signature.beats}/{time_signature.beat_unit}")
        )
    return objects


def _notation_event(
    *, event: Event, measure_to_write: _MeasureToWrite
) -> music21_note.Note | music21_note.Rest | music21_chord.Chord:
    match event:
        case Note():
            return _notation_note(note=event, tie_marks=measure_to_write.tie_marks)
        case Rest():
            return _notation_rest(rest=event, signatures=measure_to_write.signatures)
        case Chord():
            return _notation_chord(chord=event, tie_marks=measure_to_write.tie_marks)
        case _:
            assert_never(event)


def _notation_note(*, note: Note, tie_marks: Mapping[ElementId, TieMark]) -> music21_note.Note:
    music21_note_object = _note_without_marks(note=note, tie_marks=tie_marks)
    add_articulations(music21_element=music21_note_object, articulations=note.articulations)
    music21_note_object.lyrics = _lyrics_for_export(note.lyrics)
    return music21_note_object


def _note_without_marks(*, note: Note, tie_marks: Mapping[ElementId, TieMark]) -> music21_note.Note:
    music21_note_object = music21_note.Note()
    music21_note_object.id = note.element_id
    music21_note_object.pitch = pitch_for_export(note.pitch)
    music21_note_object.duration = _duration_for_export(note.duration)
    tie_mark = tie_marks.get(note.element_id)
    if tie_mark is not None:
        music21_note_object.tie = music21_tie.Tie(tie_mark.value)
    return music21_note_object


def _notation_chord(*, chord: Chord, tie_marks: Mapping[ElementId, TieMark]) -> music21_chord.Chord:
    """Each note keeps its own id and tie; music21 takes the chord's duration separately.

    The marks of all notes go on the chord, each once, as they are written on its stem.
    """
    music21_notes = [_note_without_marks(note=note, tie_marks=tie_marks) for note in chord.notes]
    music21_chord_object = music21_chord.Chord(music21_notes)
    music21_chord_object.duration = _duration_for_export(chord.duration)
    chord_articulations = tuple(
        dict.fromkeys(articulation for note in chord.notes for articulation in note.articulations)
    )
    add_articulations(music21_element=music21_chord_object, articulations=chord_articulations)
    music21_chord_object.lyrics = _lyrics_for_export(_lyrics_of_chord(chord))
    return music21_chord_object


def _lyrics_of_chord(chord: Chord) -> tuple[Lyric, ...]:
    """A chord is sung on one syllable per verse: the first of its notes that has one."""
    lyrics_by_verse: dict[int, Lyric] = {}
    for note in chord.notes:
        for lyric in note.lyrics:
            lyrics_by_verse.setdefault(lyric.verse_number, lyric)
    return tuple(lyrics_by_verse[verse] for verse in sorted(lyrics_by_verse))


def _lyrics_for_export(lyrics: tuple[Lyric, ...]) -> list[music21_note.Lyric]:
    # `applyRaw` keeps music21 from reading hyphens in the text as syllable marks.
    return [
        music21_note.Lyric(
            text=lyric.text,
            number=lyric.verse_number,
            syllabic=lyric.syllabic.value,
            applyRaw=True,
        )
        for lyric in lyrics
    ]


def _notation_rest(*, rest: Rest, signatures: SignaturesForExport) -> music21_note.Rest:
    music21_rest = music21_note.Rest()
    music21_rest.id = rest.element_id
    if rest.is_full_measure:
        measure_length = signatures.time_signature.measure_length()
        music21_rest.duration = music21_duration.Duration(
            quarterLength=quarter_length(measure_length)
        )
        music21_rest.fullMeasure = True
    else:
        music21_rest.duration = _duration_for_export(rest.duration)
    if rest.has_fermata:
        add_articulations(music21_element=music21_rest, articulations=(Articulation.FERMATA,))
    return music21_rest


def pitch_for_export(pitch: Pitch) -> music21_pitch.Pitch:
    """Return the music21 pitch of a pitch."""
    music21_pitch_object = music21_pitch.Pitch(step=pitch.step.value, octave=pitch.octave)
    if pitch.alteration != 0:
        music21_pitch_object.accidental = music21_pitch.Accidental(pitch.alteration)
    return music21_pitch_object


def _duration_for_export(duration: Duration) -> music21_duration.Duration:
    music21_type = MUSIC21_TYPE_BY_NOTE_VALUE[duration.note_value]
    # A tuplet ratio is added for the whole voice, once its groups are known.
    return music21_duration.Duration(type=music21_type, dots=duration.dots)


def quarter_length(length_in_whole_notes: Fraction) -> Fraction:
    """Convert a length in whole notes to the quarter notes music21 counts in."""
    return length_in_whole_notes * QUARTER_NOTES_PER_WHOLE_NOTE
