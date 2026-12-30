"""Read the stored JSON models of a score back into the domain `Score`."""

from fractions import Fraction
from typing import assert_never

from app.domain.score.basics.duration import Duration, TupletRatio
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.basics.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.instruments.voice_type import VoiceLineType
from app.domain.score.marks.directions import (
    ClefChange,
    Direction,
    DirectionPlace,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.jumps import NO_JUMP_MARKS, JumpMarks
from app.domain.score.marks.lyrics import Lyric
from app.domain.score.marks.repeats import NO_REPEAT_MARKS, RepeatMarks
from app.domain.score.marks.spanners import Spanner, UnpairedSpannerEnd
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from app.storage.formats.stored_elements import (
    StoredBoundingBox,
    StoredChord,
    StoredDuration,
    StoredLyric,
    StoredNote,
    StoredNoteReading,
    StoredPitch,
    StoredProvenance,
    StoredRest,
    StoredRestReading,
)
from app.storage.formats.stored_score import (
    StoredClefChange,
    StoredDirection,
    StoredDirectionPlace,
    StoredDynamicMark,
    StoredJumpMarks,
    StoredKeySignature,
    StoredMeasure,
    StoredPart,
    StoredRehearsalMark,
    StoredRepeatMarks,
    StoredScore,
    StoredTransposition,
    StoredVoice,
    StoredWordsMark,
)


def transposition_from_stored_transposition(
    stored: StoredTransposition | None,
) -> Transposition | None:
    """Read a stored transposition; None stays None."""
    if stored is None:
        return None
    return Transposition(diatonic_steps=stored.diatonic_steps, semitones=stored.semitones)


def lyrics_from_stored_lyrics(stored_lyrics: tuple[StoredLyric, ...]) -> tuple[Lyric, ...]:
    """Convert stored syllables back, which checks their invariants."""
    return tuple(
        Lyric(verse_number=stored.verse_number, text=stored.text, syllabic=stored.syllabic)
        for stored in stored_lyrics
    )


def score_from_stored_score(stored_score: StoredScore) -> Score:
    """Convert a stored score back to a domain `Score`.

    Args:
        stored_score: The validated stored score.

    Returns:
        The domain score, with every invariant checked by its constructors.

    Raises:
        app.domain.shared.validation.InvalidDomainValueError: If the stored data breaks an invariant
            of the score model, e.g. a malformed element id or duplicate ids.
    """
    parts = tuple(_part_from_stored_part(stored_part) for stored_part in stored_score.parts)
    return Score(
        title=stored_score.title,
        composer=stored_score.composer,
        date_text=stored_score.date_text,
        parts=parts,
    )


def _part_from_stored_part(stored_part: StoredPart) -> Part:
    measures = tuple(
        _measure_from_stored_measure(stored_measure) for stored_measure in stored_part.measures
    )
    voice_line_types = tuple(
        VoiceLineType(voice_number=line_type.voice_number, voice_type=line_type.voice_type)
        for line_type in stored_part.voice_line_types
    )
    spanners = tuple(
        Spanner(
            kind=stored_spanner.kind,
            start_element_id=element_id_from_text(stored_spanner.start_element_id),
            end_element_id=element_id_from_text(stored_spanner.end_element_id),
        )
        for stored_spanner in stored_part.spanners
    )
    unpaired_ends = tuple(
        UnpairedSpannerEnd(
            element_id=element_id_from_text(stored_end.element_id), kind=stored_end.kind
        )
        for stored_end in stored_part.unpaired_spanner_ends
    )
    return Part(
        element_id=element_id_from_text(stored_part.element_id),
        name=stored_part.name,
        voice_type=stored_part.voice_type,
        instrument=stored_part.instrument,
        transposition=transposition_from_stored_transposition(stored_part.transposition),
        voice_line_types=voice_line_types,
        shares_staff_with=None
        if stored_part.shares_staff_with is None
        else element_id_from_text(stored_part.shares_staff_with),
        measures=measures,
        spanners=spanners,
        unpaired_spanner_ends=unpaired_ends,
    )


def _measure_from_stored_measure(stored_measure: StoredMeasure) -> Measure:
    time_signature = None
    if stored_measure.printed_time_signature is not None:
        time_signature = TimeSignature(
            beats=stored_measure.printed_time_signature.beats,
            beat_unit=stored_measure.printed_time_signature.beat_unit,
        )
    key_signature = key_signature_from_stored_key_signature(stored_measure.printed_key_signature)
    clefs = tuple(
        StaffClef(staff_number=stored_clef.staff_number, clef=stored_clef.clef)
        for stored_clef in stored_measure.printed_clefs
    )
    voices = tuple(voice_from_stored_voice(stored_voice) for stored_voice in stored_measure.voices)
    directions = tuple(
        _direction_from_stored_direction(stored_direction)
        for stored_direction in stored_measure.directions
    )
    return Measure(
        element_id=element_id_from_text(stored_measure.element_id),
        index=stored_measure.index,
        printed_number=stored_measure.printed_number,
        printed_time_signature=time_signature,
        printed_key_signature=key_signature,
        printed_clefs=clefs,
        voices=voices,
        directions=directions,
        repeat_marks=repeat_marks_from_stored(stored_measure.repeat_marks),
        closing_bar_line=stored_measure.closing_bar_line,
        jump_marks=_jump_marks_from_stored(stored_measure.jump_marks),
        provenance=_provenance_from_stored_provenance(stored_measure.provenance),
    )


def place_from_stored_place(stored_place: StoredDirectionPlace) -> DirectionPlace:
    """Convert back where a direction stands."""
    offset = Fraction(
        numerator=stored_place.offset_numerator, denominator=stored_place.offset_denominator
    )
    return DirectionPlace(offset=offset, staff_number=stored_place.staff_number)


def _direction_from_stored_direction(stored_direction: StoredDirection) -> Direction:
    place = place_from_stored_place(stored_direction.place)
    match stored_direction:
        case StoredDynamicMark():
            return DynamicMark(place=place, dynamic=stored_direction.dynamic)
        case StoredWordsMark():
            return WordsMark(place=place, text=stored_direction.text)
        case StoredRehearsalMark():
            return RehearsalMark(place=place, text=stored_direction.text)
        case StoredClefChange():
            return ClefChange(place=place, clef=stored_direction.clef)
        case _:
            assert_never(stored_direction)


def voice_from_stored_voice(stored_voice: StoredVoice) -> Voice:
    """Read one stored voice of a bar back."""
    events = tuple(_event_from_stored_event(stored_event) for stored_event in stored_voice.events)
    events_as_read = None
    if stored_voice.events_as_read is not None:
        events_as_read = tuple(
            _event_from_stored_event(stored_event) for stored_event in stored_voice.events_as_read
        )
    return Voice(
        voice_number=stored_voice.voice_number,
        staff_number=stored_voice.staff_number,
        events=events,
        events_as_read=events_as_read,
    )


def _event_from_stored_event(stored_event: StoredNote | StoredRest | StoredChord) -> Event:
    match stored_event:
        case StoredNote():
            return _note_from_stored_note(stored_event)
        case StoredRest():
            return Rest(
                element_id=element_id_from_text(stored_event.element_id),
                duration=duration_from_stored_duration(stored_event.duration),
                is_full_measure=stored_event.is_full_measure,
                has_fermata=stored_event.has_fermata,
                provenance=_provenance_from_stored_provenance(stored_event.provenance),
            )
        case StoredChord():
            return chord_from_stored_chord(stored_event)
        case _:
            assert_never(stored_event)


def _note_from_stored_note(stored_note: StoredNote) -> Note:
    return Note(
        element_id=element_id_from_text(stored_note.element_id),
        pitch=_pitch_from_stored_pitch(stored_note.pitch),
        duration=duration_from_stored_duration(stored_note.duration),
        tied_to_next=stored_note.tied_to_next,
        articulations=stored_note.articulations,
        lyrics=lyrics_from_stored_lyrics(stored_note.lyrics),
        provenance=_provenance_from_stored_provenance(stored_note.provenance),
    )


def chord_from_stored_chord(stored_chord: StoredChord) -> Chord:
    """Convert a stored chord back to a domain chord, which checks its invariants."""
    notes = tuple(_note_from_stored_note(stored_note) for stored_note in stored_chord.notes)
    return Chord(notes=notes)


def _pitch_from_stored_pitch(stored_pitch: StoredPitch) -> Pitch:
    return Pitch(
        step=stored_pitch.step, alteration=stored_pitch.alteration, octave=stored_pitch.octave
    )


def duration_from_stored_duration(stored_duration: StoredDuration) -> Duration:
    """Convert a stored duration back, checking its invariants."""
    tuplet = None
    if stored_duration.tuplet is not None:
        tuplet = TupletRatio(
            actual_notes=stored_duration.tuplet.actual_notes,
            normal_notes=stored_duration.tuplet.normal_notes,
        )
    return Duration(note_value=stored_duration.note_value, dots=stored_duration.dots, tuplet=tuplet)


def _provenance_from_stored_provenance(stored_provenance: StoredProvenance) -> Provenance:
    alternatives = tuple(
        AlternativeReading(
            reading=event_reading_from_stored_event_reading(stored_alternative.reading),
            confidence=stored_alternative.confidence,
        )
        for stored_alternative in stored_provenance.alternative_readings
    )
    return Provenance(
        page_number=stored_provenance.page_number,
        bounding_box=bounding_box_from_stored_bounding_box(stored_provenance.bounding_box),
        confidence=stored_provenance.confidence,
        alternative_readings=alternatives,
        system_number=stored_provenance.system_number,
        origin=stored_provenance.origin,
        source_number=stored_provenance.source_number,
    )


def event_reading_from_stored_event_reading(
    stored_reading: StoredNoteReading | StoredRestReading,
) -> EventReading:
    """Convert a stored note or rest reading back to a domain reading."""
    match stored_reading:
        case StoredNoteReading():
            return NoteReading(
                pitch=_pitch_from_stored_pitch(stored_reading.pitch),
                duration=duration_from_stored_duration(stored_reading.duration),
                tied_to_next=stored_reading.tied_to_next,
            )
        case StoredRestReading():
            return RestReading(
                duration=duration_from_stored_duration(stored_reading.duration),
                is_full_measure=stored_reading.is_full_measure,
            )
        case _:
            assert_never(stored_reading)


def repeat_marks_from_stored(stored_marks: StoredRepeatMarks | None) -> RepeatMarks:
    """Convert stored repeat signs, or their absence, back to domain ones."""
    if stored_marks is None:
        return NO_REPEAT_MARKS
    return RepeatMarks(
        starts_repeat=stored_marks.starts_repeat,
        ends_repeat=stored_marks.ends_repeat,
        ending_numbers=stored_marks.ending_numbers,
    )


def key_signature_from_stored_key_signature(
    stored_key_signature: StoredKeySignature | None,
) -> KeySignature | None:
    """Convert a stored printed key signature, or its absence, back to a domain one."""
    if stored_key_signature is None:
        return None
    return KeySignature(fifths=stored_key_signature.fifths)


def bounding_box_from_stored_bounding_box(stored_box: StoredBoundingBox) -> BoundingBox:
    """Convert a stored box back to the domain, which checks it lies on the page.

    Raises:
        InvalidDomainValueError: If the box is empty or lies outside the page.
    """
    return BoundingBox(x0=stored_box.x0, y0=stored_box.y0, x1=stored_box.x1, y1=stored_box.y1)


def _jump_marks_from_stored(stored_marks: StoredJumpMarks | None) -> JumpMarks:
    if stored_marks is None:
        return NO_JUMP_MARKS
    return JumpMarks(
        has_segno=stored_marks.has_segno,
        starts_coda=stored_marks.starts_coda,
        leaves_for_coda=stored_marks.leaves_for_coda,
        ends_at_fine=stored_marks.ends_at_fine,
        jump=stored_marks.jump,
    )
