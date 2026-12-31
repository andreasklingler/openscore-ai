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

from dataclasses import dataclass

from music21 import chord as music21_chord
from music21 import instrument as music21_instrument
from music21 import metadata as music21_metadata
from music21 import note as music21_note
from music21 import stream as music21_stream
from music21 import style as music21_style
from music21 import tempo as music21_tempo
from music21 import text as music21_text
from music21.midi import MidiFile
from music21.midi.translate import music21ObjectToMidiFile
from music21.musicxml.m21ToXml import GeneralObjectExporter

from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score
from app.domain.score.views.playback_order import (
    jump_marks_of_parts,
    playback_order,
    repeat_marks_of_parts,
)
from app.exporters.musicxml.element_id_check import require_element_ids_written_once
from app.exporters.musicxml.music21_notes import (
    insert_notation_part,
    pitch_for_export,
    quarter_length,
    sound_of_instrument,
)
from app.exporters.musicxml.title_credits import (
    TitleCredit,
    printed_title_credits_of_score,
    title_credits_of_score,
    voice_sheet_credits_of_score,
)
from app.exporters.notation.music21_overfull_bars import bars_kept_as_read
from app.exporters.sound.midi_settings import MidiSettings
from app.exporters.sound.midi_tracks import MidiTrack, channel_of_track, midi_tracks_of_part
from app.exporters.sound.sounding_notes import SoundingNote, shared_measure_lengths

UNKNOWN_TEXT = ""
"""Written for an unknown title or composer, so music21 does not invent "Music21 Fragment"."""

DATE_TEXT_FIELD_NAME = "date-text"
"""The `miscellaneous-field` that holds the date. MusicXML has no element for a piece's date."""
# The orange of `--color-corrected` in the frontend (docs/spec/visual-design.md).
MARK_COLOR = "#C2410C"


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
    lines, see `app/exporters/musicxml/title_credits.py`, and the marked notes and rests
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


def musicxml_for_voice_sheet_from_score(*, score: Score, voice_name: str) -> bytes:
    """Write the MusicXML a voice sheet is engraved from: all black, headed by the voice name.

    Args:
        score: The score of the sheet.
        voice_name: The voice or voices on it.

    Returns:
        The MusicXML file, UTF-8 encoded.

    Raises:
        ElementIdsNotWrittenError: If an element id did not make it into the file exactly once.
    """
    content = _NotationContent(
        title_credits=voice_sheet_credits_of_score(score=score, voice_name=voice_name)
    )
    return _musicxml_with_content(score=score, content=content)


def _musicxml_with_content(*, score: Score, content: _NotationContent) -> bytes:
    """Write the score as MusicXML with these texts above the music and these marks."""
    music21_score = _music21_score_with_metadata(score)
    for title_credit in content.title_credits:
        music21_score.insert(0, _music21_text_box(title_credit))
    for part in score.parts:
        insert_notation_part(music21_score=music21_score, part=part)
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
    measure_lengths = shared_measure_lengths(score.parts)
    for part in score.parts:
        midi_tracks = midi_tracks_of_part(
            part, measure_order=measure_order, measure_lengths=measure_lengths
        )
        for midi_track in midi_tracks:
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


# Writing playback, for MIDI.


def _give_each_track_its_channel(midi_file: MidiFile) -> None:
    """Set the channels after translation: music21 gives all tracks with the same sound one."""
    _tempo_track, *voice_line_tracks = midi_file.tracks
    for track_index, track in enumerate(voice_line_tracks):
        track.setChannel(channel_of_track(track_index))


def _playback_part(*, midi_track: MidiTrack, settings: MidiSettings) -> music21_stream.Part:
    music21_instrument_object = music21_instrument.Instrument()
    instrument_sound = sound_of_instrument(midi_track.instrument)
    if instrument_sound is None or instrument_sound.general_midi_program is None:
        music21_instrument_object.midiProgram = settings.general_midi_program
    else:
        music21_instrument_object.midiProgram = instrument_sound.general_midi_program
    # music21 names the MIDI track after its instrument's part name.
    music21_instrument_object.partName = midi_track.name
    music21_part = music21_stream.Part()
    music21_part.insert(0, music21_instrument_object)
    for sounding_note in midi_track.notes:
        music21_part.insert(quarter_length(sounding_note.start), _playback_note(sounding_note))
    return music21_part


def _playback_note(sounding_note: SoundingNote) -> music21_note.Note:
    music21_note_object = music21_note.Note()
    music21_note_object.pitch = pitch_for_export(sounding_note.pitch)
    music21_note_object.quarterLength = quarter_length(sounding_note.length)
    music21_note_object.volume.velocity = sounding_note.velocity
    return music21_note_object
