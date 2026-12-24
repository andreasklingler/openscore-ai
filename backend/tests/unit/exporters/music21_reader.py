"""Read exported files back with music21, into plain typed records the tests compare.

Tests read back with an independent reader, so a round trip checks the written file, not our
own writer's idea of it.
"""

# music21's `Stream.insert` and `Stream.append` have partly untyped signatures, and its
# iterators return partly unknown types. As in app/exporters/musicxml/music21_export.py,
# the rules for unknown types are switched off in this one test helper only (agreed with
# the spec keeper).
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from dataclasses import dataclass
from fractions import Fraction

from music21 import clef as music21_clef
from music21 import converter, key, meter, midi, note, stream, tempo, text


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackEvent:
    """A note or rest as music21 reads it from the file. music21 does not read ids back."""

    pitch_name: str | None
    quarter_length: Fraction
    tie_type: str | None
    is_full_measure_rest: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackMeasure:
    """A measure as music21 reads it from the file."""

    number: int
    clef_name: str | None
    key_fifths: int | None
    time_signature: str | None
    events_by_voice: dict[str, tuple[ReadBackEvent, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackPart:
    """A part as music21 reads it from the file."""

    name: str | None
    measures: tuple[ReadBackMeasure, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackScore:
    """A MusicXML file as music21 reads it."""

    title: str | None
    composer: str | None
    parts: tuple[ReadBackPart, ...]
    credit_texts: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackMidiNote:
    """A note of a MIDI file: pitch name, start and length in quarter notes."""

    pitch_name: str
    start: Fraction
    quarter_length: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadBackMidi:
    """A MIDI file as music21 reads it."""

    notes_per_track: tuple[tuple[ReadBackMidiNote, ...], ...]
    tempos: tuple[float, ...]
    midi_programs: tuple[int, ...]
    track_names: tuple[str | None, ...]
    channels_per_track: tuple[frozenset[int], ...]


def read_back_musicxml(musicxml: bytes) -> ReadBackScore:
    music21_score = converter.parse(musicxml, format="musicxml")
    if not isinstance(music21_score, stream.Score):
        message = "expected a score"
        raise TypeError(message)
    score_metadata = music21_score.metadata
    credit_texts = tuple(
        str(text_box.content) for text_box in music21_score.getElementsByClass(text.TextBox)
    )
    parts = tuple(_read_back_part(music21_part) for music21_part in music21_score.parts)
    return ReadBackScore(
        title=None if score_metadata is None else score_metadata.bestTitle,
        composer=None if score_metadata is None else score_metadata.composer,
        parts=parts,
        credit_texts=credit_texts,
    )


def read_back_midi(midi_bytes: bytes) -> ReadBackMidi:
    parsed_score = converter.parse(midi_bytes, format="midi")
    if not isinstance(parsed_score, stream.Score):
        message = "expected a score"
        raise TypeError(message)
    # music21 splits notes at the bar lines it guesses and ties the pieces; join them again.
    music21_score = parsed_score.stripTies()
    notes_per_track = tuple(
        tuple(_read_back_midi_note(music21_note) for music21_note in music21_part.flatten().notes)
        for music21_part in music21_score.parts
    )
    tempos = tuple(
        float(mark.number)
        for mark in music21_score.recurse().getElementsByClass(tempo.MetronomeMark)
    )
    track_names = tuple(music21_part.partName for music21_part in music21_score.parts)
    return ReadBackMidi(
        notes_per_track=notes_per_track,
        tempos=tempos,
        midi_programs=_midi_programs_in_file(midi_bytes),
        track_names=track_names,
        channels_per_track=_note_channels_per_track(midi_bytes),
    )


def _midi_programs_in_file(midi_bytes: bytes) -> tuple[int, ...]:
    """The sounds the file asks for, read from its events.

    Not from music21's instruments: it guesses those from track names, so a track called
    "Soprano" would get a singer's sound that is not in the file.
    """
    midi_file = midi.MidiFile()
    midi_file.readstr(midi_bytes)
    return tuple(
        event.data
        for track in midi_file.tracks
        for event in track.events
        if event.type == midi.ChannelVoiceMessages.PROGRAM_CHANGE and isinstance(event.data, int)
    )


def _note_channels_per_track(midi_bytes: bytes) -> tuple[frozenset[int], ...]:
    """The channels the notes of each track are on, without the leading tempo track."""
    midi_file = midi.MidiFile()
    midi_file.readstr(midi_bytes)
    _tempo_track, *voice_line_tracks = midi_file.tracks
    return tuple(
        frozenset(event.channel for event in track.events if event.isNoteOn() or event.isNoteOff())
        for track in voice_line_tracks
    )


def _read_back_part(music21_part: stream.Part) -> ReadBackPart:
    measures = tuple(
        _read_back_measure(music21_measure)
        for music21_measure in music21_part.getElementsByClass(stream.Measure)
    )
    return ReadBackPart(name=music21_part.partName, measures=measures)


def _read_back_measure(music21_measure: stream.Measure) -> ReadBackMeasure:
    clefs = list(music21_measure.getElementsByClass(music21_clef.Clef))
    keys = list(music21_measure.getElementsByClass(key.KeySignature))
    time_signatures = list(music21_measure.getElementsByClass(meter.TimeSignature))
    voices = list(music21_measure.voices)
    events_by_voice: dict[str, tuple[ReadBackEvent, ...]] = {}
    if voices:
        for voice in voices:
            events_by_voice[str(voice.id)] = tuple(
                _read_back_event(event) for event in voice.notesAndRests
            )
    else:
        events_by_voice["1"] = tuple(
            _read_back_event(event) for event in music21_measure.notesAndRests
        )
    return ReadBackMeasure(
        number=int(music21_measure.number),
        clef_name=type(clefs[0]).__name__ if clefs else None,
        key_fifths=keys[0].sharps if keys else None,
        time_signature=time_signatures[0].ratioString if time_signatures else None,
        events_by_voice=events_by_voice,
    )


def _read_back_event(event: note.GeneralNote) -> ReadBackEvent:
    pitch_name = event.pitch.nameWithOctave if isinstance(event, note.Note) else None
    tie_type = None if event.tie is None else str(event.tie.type)
    is_full_measure_rest = isinstance(event, note.Rest) and event.fullMeasure is True
    return ReadBackEvent(
        pitch_name=pitch_name,
        quarter_length=Fraction(event.quarterLength),
        tie_type=tie_type,
        is_full_measure_rest=is_full_measure_rest,
    )


def _read_back_midi_note(music21_note: note.NotRest) -> ReadBackMidiNote:
    pitch_name = music21_note.pitch.nameWithOctave if isinstance(music21_note, note.Note) else ""
    return ReadBackMidiNote(
        pitch_name=pitch_name,
        start=Fraction(music21_note.offset),
        quarter_length=Fraction(music21_note.quarterLength),
    )
