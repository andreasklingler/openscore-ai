"""Write a `Score` as MusicXML or MIDI with music21.

Only this module and `music21_marks.py` import music21.

The public functions take our types and return bytes, so no music21 object leaves this module.
Calls into music21 pass offsets and items by position: its parameter names (`offsetOrItemOrList`,
`itemOrNone`) read worse than the positional call.
Everything that can be decided without music21 (ties, timing, default signatures) is decided in
the typed modules next to this one; this module only translates.
"""

# music21's `Stream.insert` and `Stream.append` have partly untyped signatures, so pyright
# strict reports every call to them. Andreas accepted music21's typing gaps in this one adapter
# module (docs/spec/stages/6-export.md). Only that rule is switched off, only here, and no
# music21 object leaves the module.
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
from music21 import metadata as music21_metadata
from music21 import meter as music21_meter
from music21 import note as music21_note
from music21 import pitch as music21_pitch
from music21 import stream as music21_stream
from music21 import style as music21_style
from music21 import tempo as music21_tempo
from music21 import text as music21_text
from music21 import tie as music21_tie
from music21.midi import MidiFile
from music21.midi.translate import music21ObjectToMidiFile
from music21.musicxml.m21ToXml import GeneralObjectExporter

from app.domain.score.basics.duration import (
    QUARTER_NOTES_PER_WHOLE_NOTE,
    Duration,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.lyrics import (
    Lyric,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.score.views.effective_signatures import (
    effective_signatures,
    signatures_after_measure,
)
from app.domain.score.views.playback_order import (
    jump_marks_of_parts,
    playback_order,
    repeat_marks_of_parts,
)
from app.exporters.notation.element_id_check import (
    require_element_ids_written_once,
)
from app.exporters.notation.music21_bar_lines import (
    add_closing_bar_lines,
)
from app.exporters.notation.music21_jumps import (
    add_jumps,
)
from app.exporters.notation.music21_marks import (
    add_articulations,
    add_spanners,
    insert_directions,
    music21_clef_of,
)
from app.exporters.notation.music21_overfull_bars import (
    bars_kept_as_read,
)
from app.exporters.notation.music21_repeats import (
    add_repeats,
)
from app.exporters.notation.music21_tuplets import (
    MUSIC21_TYPE_BY_NOTE_VALUE,
    mark_tuplet_groups,
)
from app.exporters.notation.part_staves import (
    directions_on_staff,
    staff_numbers_of_part,
    voices_on_staff,
)
from app.exporters.notation.title_credits import (
    TitleCredit,
    printed_title_credits_of_score,
    title_credits_of_score,
)
from app.exporters.sound.instrument_sounds import (
    INSTRUMENT_SOUNDS,
    InstrumentSound,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from app.exporters.sound.midi_tracks import (
    MidiTrack,
    channel_of_track,
    midi_tracks_of_part,
)
from app.exporters.sound.signatures_for_export import (
    SignaturesForExport,
    signature_changes,
    signatures_for_export,
)
from app.exporters.sound.sounding_notes import (
    SoundingNote,
)
from app.exporters.sound.tie_marks import (
    TieMark,
    tie_marks_of_part,
)

UNKNOWN_TEXT = ""
"""Written for an unknown title or composer, so music21 does not invent "Music21 Fragment"."""

DATE_TEXT_FIELD_NAME = "date-text"
"""The `miscellaneous-field` that holds the date. MusicXML has no element for a piece's date."""
# The orange of `--color-corrected` in the frontend (docs/spec/visual-design.md).
MARK_COLOR = "#C2410C"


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


@dataclass(frozen=True, slots=True, kw_only=True)
class _NotationContent:
    """What a MusicXML file holds besides the parts of the score.

    Attributes:
        title_credits: The texts printed above the music.
        marked_element_ids: Notes and rests drawn in `MARK_COLOR`.
    """

    title_credits: tuple[TitleCredit, ...]
    marked_element_ids: frozenset[ElementId] = frozenset()


def musicxml_from_score(score: Score) -> bytes:
    """Write a score as a MusicXML file that keeps our element ids.

    Measures, notes and rests carry their element id as the MusicXML `id` attribute, so the
    review screen can highlight them after Verovio has drawn the file. A part with a known
    instrument names it, with its General MIDI sound. A part over several staves is one
    MusicXML part with a brace and a clef per staff.

    Args:
        score: The score to write.

    Returns:
        The MusicXML file, UTF-8 encoded.

    Raises:
        ElementIdsNotWrittenError: If an element id did not make it into the file exactly once.
    """
    content = _NotationContent(title_credits=title_credits_of_score(score))
    return _musicxml_with_content(score=score, content=content)


def musicxml_for_engraving_from_score(
    score: Score, *, marked_element_ids: frozenset[ElementId] = frozenset()
) -> bytes:
    """Write the MusicXML the PDF is engraved from.

    It is the file of `musicxml_from_score` with the title, composer and date wrapped into
    lines, see `app/exporters/notation/title_credits.py`, and the marked notes and rests
    drawn in colour.

    Args:
        score: The score to write.
        marked_element_ids: Notes and rests that were corrected automatically and not confirmed.

    Returns:
        The MusicXML file, UTF-8 encoded.

    Raises:
        ElementIdsNotWrittenError: If an element id did not make it into the file exactly once.
    """
    content = _NotationContent(
        title_credits=printed_title_credits_of_score(score),
        marked_element_ids=marked_element_ids,
    )
    return _musicxml_with_content(score=score, content=content)


def _musicxml_with_content(*, score: Score, content: _NotationContent) -> bytes:
    """Write the score as MusicXML with these texts above the music and these marks."""
    music21_score = _music21_score_with_metadata(score)
    for title_credit in content.title_credits:
        music21_score.insert(0, _music21_text_box(title_credit))
    for part in score.parts:
        _insert_notation_part(music21_score=music21_score, part=part)
    _color_elements(music21_score=music21_score, element_ids=content.marked_element_ids)
    with bars_kept_as_read():
        musicxml: bytes = GeneralObjectExporter(music21_score).parse()
    require_element_ids_written_once(score=score, musicxml=musicxml)
    return musicxml


def midi_from_score(*, score: Score, settings: MidiSettings) -> bytes:
    """Write a score as a MIDI file: every voice line as one track, ties joined into one note.

    A track of a part with an instrument plays with that instrument's sound, every other track
    with the configured one.

    Repeats, endings and jumps are played out, in the same order in every track.

    Each track plays on its own MIDI channel, as far as there are enough channels.

    Args:
        score: The score to write.
        settings: Tempo and sound of the file.

    Returns:
        The standard MIDI file.
    """
    music21_score = _music21_score_with_metadata(score)
    tempo_mark = music21_tempo.MetronomeMark(number=settings.tempo_in_quarter_notes_per_minute)
    music21_score.insert(0, tempo_mark)
    measure_order = playback_order(
        repeat_marks_of_parts(score.parts), jump_marks=jump_marks_of_parts(score.parts)
    )
    for part in score.parts:
        for midi_track in midi_tracks_of_part(part, measure_order=measure_order):
            playback_part = _playback_part(midi_track=midi_track, settings=settings)
            music21_score.insert(0, playback_part)
    midi_file = music21ObjectToMidiFile(music21_score)
    _give_each_track_its_channel(midi_file)
    midi_bytes: bytes = midi_file.writestr()
    return midi_bytes


def _music21_score_with_metadata(score: Score) -> music21_stream.Score:
    score_metadata = music21_metadata.Metadata()
    score_metadata.title = UNKNOWN_TEXT if score.title is None else score.title
    score_metadata.composer = UNKNOWN_TEXT if score.composer is None else score.composer
    if score.date_text:
        # Not `dateCreated`: music21 parses it and rewrites dates, e.g. "1891" as "1891/--/--".
        score_metadata.addCustom(name=DATE_TEXT_FIELD_NAME, value=score.date_text)
    music21_score = music21_stream.Score()
    music21_score.metadata = score_metadata
    return music21_score


# Writing notation, for MusicXML.


def _music21_text_box(title_credit: TitleCredit) -> music21_text.TextBox:
    """music21 writes a text box of a score as a MusicXML `credit` on the first page."""
    placement = title_credit.placement
    text_style = music21_style.TextStyle()
    text_style.absoluteX = placement.x_in_tenths
    text_style.absoluteY = placement.y_in_tenths
    text_style.alignHorizontal = placement.alignment.value
    text_style.alignVertical = "top"
    text_style.justify = placement.alignment.value
    text_style.fontSize = placement.font_size
    text_box = music21_text.TextBox(content=title_credit.text)
    text_box.style = text_style
    return text_box


def _color_elements(
    *, music21_score: music21_stream.Score, element_ids: frozenset[ElementId]
) -> None:
    """Draw the notes and rests with these ids in `MARK_COLOR`; chord notes have their own ids."""
    for element in music21_score.recurse().notesAndRests:
        notes_and_rests = element.notes if isinstance(element, music21_chord.Chord) else (element,)
        for note_or_rest in notes_and_rests:
            if note_or_rest.id in element_ids:
                note_or_rest.style.color = MARK_COLOR


def _insert_notation_part(*, music21_score: music21_stream.Score, part: Part) -> None:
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
    instrument_sound = _instrument_sound(part.instrument)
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
        music21_instrument_object.transposition = _music21_interval(part.transposition)
    # Without it, music21 replaces the part's name with an empty one.
    music21_instrument_object.partName = part.name
    return music21_instrument_object


def _music21_interval(transposition: Transposition) -> music21_interval.Interval:
    # music21 counts intervals from 1 (a unison), negative downwards: a second down is -2.
    steps = transposition.diatonic_steps
    generic_interval = steps + 1 if steps >= 0 else steps - 1
    return music21_interval.intervalFromGenericAndChromatic(
        generic_interval, transposition.semitones
    )


def _instrument_sound(instrument: Instrument | None) -> InstrumentSound | None:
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
    music21_note_object.lyrics = _music21_lyrics(note.lyrics)
    return music21_note_object


def _note_without_marks(*, note: Note, tie_marks: Mapping[ElementId, TieMark]) -> music21_note.Note:
    music21_note_object = music21_note.Note()
    music21_note_object.id = note.element_id
    music21_note_object.pitch = _music21_pitch(note.pitch)
    music21_note_object.duration = _music21_duration(note.duration)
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
    music21_chord_object.duration = _music21_duration(chord.duration)
    chord_articulations = tuple(
        dict.fromkeys(articulation for note in chord.notes for articulation in note.articulations)
    )
    add_articulations(music21_element=music21_chord_object, articulations=chord_articulations)
    music21_chord_object.lyrics = _music21_lyrics(_lyrics_of_chord(chord))
    return music21_chord_object


def _lyrics_of_chord(chord: Chord) -> tuple[Lyric, ...]:
    """A chord is sung on one syllable per verse: the first of its notes that has one."""
    lyrics_by_verse: dict[int, Lyric] = {}
    for note in chord.notes:
        for lyric in note.lyrics:
            lyrics_by_verse.setdefault(lyric.verse_number, lyric)
    return tuple(lyrics_by_verse[verse] for verse in sorted(lyrics_by_verse))


def _music21_lyrics(lyrics: tuple[Lyric, ...]) -> list[music21_note.Lyric]:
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
            quarterLength=_quarter_length(measure_length)
        )
        music21_rest.fullMeasure = True
    else:
        music21_rest.duration = _music21_duration(rest.duration)
    if rest.has_fermata:
        add_articulations(music21_element=music21_rest, articulations=(Articulation.FERMATA,))
    return music21_rest


def _music21_pitch(pitch: Pitch) -> music21_pitch.Pitch:
    music21_pitch_object = music21_pitch.Pitch(step=pitch.step.value, octave=pitch.octave)
    if pitch.alteration != 0:
        music21_pitch_object.accidental = music21_pitch.Accidental(pitch.alteration)
    return music21_pitch_object


def _music21_duration(duration: Duration) -> music21_duration.Duration:
    music21_type = MUSIC21_TYPE_BY_NOTE_VALUE[duration.note_value]
    # A tuplet ratio is added for the whole voice, once its groups are known.
    return music21_duration.Duration(type=music21_type, dots=duration.dots)


def _quarter_length(length_in_whole_notes: Fraction) -> Fraction:
    return length_in_whole_notes * QUARTER_NOTES_PER_WHOLE_NOTE


# Writing playback, for MIDI.


def _give_each_track_its_channel(midi_file: MidiFile) -> None:
    """Set the channels after translation: music21 gives all tracks with the same sound one."""
    _tempo_track, *voice_line_tracks = midi_file.tracks
    for track_index, track in enumerate(voice_line_tracks):
        track.setChannel(channel_of_track(track_index))


def _playback_part(*, midi_track: MidiTrack, settings: MidiSettings) -> music21_stream.Part:
    music21_instrument_object = music21_instrument.Instrument()
    instrument_sound = _instrument_sound(midi_track.instrument)
    if instrument_sound is None or instrument_sound.general_midi_program is None:
        music21_instrument_object.midiProgram = settings.general_midi_program
    else:
        music21_instrument_object.midiProgram = instrument_sound.general_midi_program
    # music21 names the MIDI track after its instrument's part name.
    music21_instrument_object.partName = midi_track.name
    music21_part = music21_stream.Part()
    music21_part.insert(0, music21_instrument_object)
    for sounding_note in midi_track.notes:
        music21_part.insert(_quarter_length(sounding_note.start), _playback_note(sounding_note))
    return music21_part


def _playback_note(sounding_note: SoundingNote) -> music21_note.Note:
    music21_note_object = music21_note.Note()
    music21_note_object.pitch = _music21_pitch(sounding_note.pitch)
    music21_note_object.quarterLength = _quarter_length(sounding_note.length)
    music21_note_object.volume.velocity = sounding_note.velocity
    return music21_note_object
