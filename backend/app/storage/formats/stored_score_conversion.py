"""Conversions between the domain `Score` and the `StoredScore` that is saved as JSON.

The domain constructors check every invariant again when a stored score is turned back into a
`Score`, because data from the database is boundary data. The reading and key signature
conversions are public, because stored score edits contain readings and key signatures too; the
bounding box conversions are public, because stored page layouts contain boxes.
"""

from fractions import Fraction
from typing import assert_never

from app.domain.score.basics.duration import (
    Duration,
    TupletRatio,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.basics.signatures import (
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
)
from app.domain.score.marks.directions import (
    ClefChange,
    Direction,
    DirectionPlace,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.jumps import (
    NO_JUMP_MARKS,
    JumpMarks,
)
from app.domain.score.marks.lyrics import (
    Lyric,
)
from app.domain.score.marks.repeats import (
    NO_REPEAT_MARKS,
    RepeatMarks,
)
from app.domain.score.marks.spanners import (
    Spanner,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
    StoredAlternativeReading,
    StoredBoundingBox,
    StoredChord,
    StoredClefChange,
    StoredDirection,
    StoredDirectionPlace,
    StoredDuration,
    StoredDynamicMark,
    StoredJumpMarks,
    StoredKeySignature,
    StoredLyric,
    StoredMeasure,
    StoredNote,
    StoredNoteReading,
    StoredPart,
    StoredPitch,
    StoredProvenance,
    StoredRehearsalMark,
    StoredRepeatMarks,
    StoredRest,
    StoredRestReading,
    StoredScore,
    StoredSpanner,
    StoredStaffClef,
    StoredTimeSignature,
    StoredTransposition,
    StoredTupletRatio,
    StoredUnpairedSpannerEnd,
    StoredVoice,
    StoredVoiceLineType,
    StoredWordsMark,
)

# From the domain score to the stored score


def stored_score_from_score(score: Score) -> StoredScore:
    """Convert a domain `Score` to the model that is stored as JSON.

    Args:
        score: The score to store.

    Returns:
        The same score as a `StoredScore` in the current format.
    """
    stored_parts = tuple(_stored_part_from_part(part) for part in score.parts)
    return StoredScore(
        format_version=CURRENT_SCORE_FORMAT_VERSION,
        title=score.title,
        composer=score.composer,
        date_text=score.date_text,
        parts=stored_parts,
    )


def _stored_part_from_part(part: Part) -> StoredPart:
    stored_measures = tuple(_stored_measure_from_measure(measure) for measure in part.measures)
    stored_voice_line_types = tuple(
        StoredVoiceLineType(voice_number=line_type.voice_number, voice_type=line_type.voice_type)
        for line_type in part.voice_line_types
    )
    stored_spanners = tuple(
        StoredSpanner(
            kind=spanner.kind,
            start_element_id=spanner.start_element_id,
            end_element_id=spanner.end_element_id,
        )
        for spanner in part.spanners
    )
    stored_unpaired_ends = tuple(
        StoredUnpairedSpannerEnd(element_id=unpaired_end.element_id, kind=unpaired_end.kind)
        for unpaired_end in part.unpaired_spanner_ends
    )
    return StoredPart(
        element_id=part.element_id,
        name=part.name,
        voice_type=part.voice_type,
        instrument=part.instrument,
        transposition=stored_transposition_from_transposition(part.transposition),
        voice_line_types=stored_voice_line_types,
        shares_staff_with=part.shares_staff_with,
        measures=stored_measures,
        spanners=stored_spanners,
        unpaired_spanner_ends=stored_unpaired_ends,
    )


def stored_transposition_from_transposition(
    transposition: Transposition | None,
) -> StoredTransposition | None:
    """Turn a transposition into its stored form; None stays None."""
    if transposition is None:
        return None
    return StoredTransposition(
        diatonic_steps=transposition.diatonic_steps, semitones=transposition.semitones
    )


def transposition_from_stored_transposition(
    stored: StoredTransposition | None,
) -> Transposition | None:
    """Read a stored transposition; None stays None."""
    if stored is None:
        return None
    return Transposition(diatonic_steps=stored.diatonic_steps, semitones=stored.semitones)


def _stored_measure_from_measure(measure: Measure) -> StoredMeasure:
    stored_time_signature = None
    if measure.printed_time_signature is not None:
        stored_time_signature = StoredTimeSignature(
            beats=measure.printed_time_signature.beats,
            beat_unit=measure.printed_time_signature.beat_unit,
        )
    stored_key_signature = stored_key_signature_from_key_signature(measure.printed_key_signature)
    stored_clefs = tuple(
        StoredStaffClef(staff_number=staff_clef.staff_number, clef=staff_clef.clef)
        for staff_clef in measure.printed_clefs
    )
    stored_voices = tuple(_stored_voice_from_voice(voice) for voice in measure.voices)
    stored_directions = tuple(
        _stored_direction_from_direction(direction) for direction in measure.directions
    )
    return StoredMeasure(
        element_id=measure.element_id,
        index=measure.index,
        printed_number=measure.printed_number,
        printed_time_signature=stored_time_signature,
        printed_key_signature=stored_key_signature,
        printed_clefs=stored_clefs,
        voices=stored_voices,
        directions=stored_directions,
        repeat_marks=_stored_repeat_marks_from_repeat_marks(measure.repeat_marks),
        closing_bar_line=measure.closing_bar_line,
        jump_marks=_stored_jump_marks_from_jump_marks(measure.jump_marks),
        provenance=_stored_provenance_from_provenance(measure.provenance),
    )


def _stored_direction_from_direction(direction: Direction) -> StoredDirection:
    stored_place = StoredDirectionPlace(
        offset_numerator=direction.place.offset.numerator,
        offset_denominator=direction.place.offset.denominator,
        staff_number=direction.place.staff_number,
    )
    match direction:
        case DynamicMark():
            return StoredDynamicMark(place=stored_place, dynamic=direction.dynamic)
        case WordsMark():
            return StoredWordsMark(place=stored_place, text=direction.text)
        case RehearsalMark():
            return StoredRehearsalMark(place=stored_place, text=direction.text)
        case ClefChange():
            return StoredClefChange(place=stored_place, clef=direction.clef)
        case _:
            assert_never(direction)


def _stored_voice_from_voice(voice: Voice) -> StoredVoice:
    stored_events = tuple(_stored_event_from_event(event) for event in voice.events)
    stored_events_as_read = None
    if voice.events_as_read is not None:
        stored_events_as_read = tuple(
            _stored_event_from_event(event) for event in voice.events_as_read
        )
    return StoredVoice(
        voice_number=voice.voice_number,
        staff_number=voice.staff_number,
        events=stored_events,
        events_as_read=stored_events_as_read,
    )


def _stored_event_from_event(event: Event) -> StoredNote | StoredRest | StoredChord:
    match event:
        case Note():
            return _stored_note_from_note(event)
        case Rest():
            return StoredRest(
                element_id=event.element_id,
                duration=stored_duration_from_duration(event.duration),
                is_full_measure=event.is_full_measure,
                has_fermata=event.has_fermata,
                provenance=_stored_provenance_from_provenance(event.provenance),
            )
        case Chord():
            return stored_chord_from_chord(event)
        case _:
            assert_never(event)


def _stored_note_from_note(note: Note) -> StoredNote:
    return StoredNote(
        element_id=note.element_id,
        pitch=_stored_pitch_from_pitch(note.pitch),
        duration=stored_duration_from_duration(note.duration),
        tied_to_next=note.tied_to_next,
        articulations=note.articulations,
        lyrics=stored_lyrics_from_lyrics(note.lyrics),
        provenance=_stored_provenance_from_provenance(note.provenance),
    )


def stored_lyrics_from_lyrics(lyrics: tuple[Lyric, ...]) -> tuple[StoredLyric, ...]:
    """Convert the syllables of a note to their stored models."""
    return tuple(
        StoredLyric(verse_number=lyric.verse_number, text=lyric.text, syllabic=lyric.syllabic)
        for lyric in lyrics
    )


def lyrics_from_stored_lyrics(stored_lyrics: tuple[StoredLyric, ...]) -> tuple[Lyric, ...]:
    """Convert stored syllables back, which checks their invariants."""
    return tuple(
        Lyric(verse_number=stored.verse_number, text=stored.text, syllabic=stored.syllabic)
        for stored in stored_lyrics
    )


def stored_chord_from_chord(chord: Chord) -> StoredChord:
    """Convert a chord and its notes to their stored model."""
    stored_notes = tuple(_stored_note_from_note(note) for note in chord.notes)
    return StoredChord(notes=stored_notes)


def _stored_pitch_from_pitch(pitch: Pitch) -> StoredPitch:
    return StoredPitch(step=pitch.step, alteration=pitch.alteration, octave=pitch.octave)


def stored_duration_from_duration(duration: Duration) -> StoredDuration:
    """Convert a duration to its stored model."""
    stored_tuplet = None
    if duration.tuplet is not None:
        stored_tuplet = StoredTupletRatio(
            actual_notes=duration.tuplet.actual_notes, normal_notes=duration.tuplet.normal_notes
        )
    return StoredDuration(note_value=duration.note_value, dots=duration.dots, tuplet=stored_tuplet)


def _stored_provenance_from_provenance(provenance: Provenance) -> StoredProvenance:
    stored_alternatives = tuple(
        StoredAlternativeReading(
            reading=stored_event_reading_from_event_reading(alternative.reading),
            confidence=alternative.confidence,
        )
        for alternative in provenance.alternative_readings
    )
    return StoredProvenance(
        page_number=provenance.page_number,
        bounding_box=stored_bounding_box_from_bounding_box(provenance.bounding_box),
        confidence=provenance.confidence,
        alternative_readings=stored_alternatives,
        system_number=provenance.system_number,
        origin=provenance.origin,
        source_number=provenance.source_number,
    )


def stored_bounding_box_from_bounding_box(bounding_box: BoundingBox) -> StoredBoundingBox:
    """Convert a box on the page to its stored model."""
    return StoredBoundingBox(
        x0=bounding_box.x0, y0=bounding_box.y0, x1=bounding_box.x1, y1=bounding_box.y1
    )


def stored_event_reading_from_event_reading(
    reading: EventReading,
) -> StoredNoteReading | StoredRestReading:
    """Convert a note or rest reading to its stored model."""
    match reading:
        case NoteReading():
            return StoredNoteReading(
                pitch=_stored_pitch_from_pitch(reading.pitch),
                duration=stored_duration_from_duration(reading.duration),
                tied_to_next=reading.tied_to_next,
            )
        case RestReading():
            return StoredRestReading(
                duration=stored_duration_from_duration(reading.duration),
                is_full_measure=reading.is_full_measure,
            )
        case _:
            assert_never(reading)


# From the stored score back to the domain score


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
    voices = tuple(_voice_from_stored_voice(stored_voice) for stored_voice in stored_measure.voices)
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
        repeat_marks=_repeat_marks_from_stored(stored_measure.repeat_marks),
        closing_bar_line=stored_measure.closing_bar_line,
        jump_marks=_jump_marks_from_stored(stored_measure.jump_marks),
        provenance=_provenance_from_stored_provenance(stored_measure.provenance),
    )


def _direction_from_stored_direction(stored_direction: StoredDirection) -> Direction:
    place = DirectionPlace(
        offset=Fraction(
            numerator=stored_direction.place.offset_numerator,
            denominator=stored_direction.place.offset_denominator,
        ),
        staff_number=stored_direction.place.staff_number,
    )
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


def _voice_from_stored_voice(stored_voice: StoredVoice) -> Voice:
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


# Repeat marks, in both directions


def _stored_repeat_marks_from_repeat_marks(repeat_marks: RepeatMarks) -> StoredRepeatMarks | None:
    if repeat_marks == NO_REPEAT_MARKS:
        return None
    return StoredRepeatMarks(
        starts_repeat=repeat_marks.starts_repeat,
        ends_repeat=repeat_marks.ends_repeat,
        ending_numbers=repeat_marks.ending_numbers,
    )


def _repeat_marks_from_stored(stored_marks: StoredRepeatMarks | None) -> RepeatMarks:
    if stored_marks is None:
        return NO_REPEAT_MARKS
    return RepeatMarks(
        starts_repeat=stored_marks.starts_repeat,
        ends_repeat=stored_marks.ends_repeat,
        ending_numbers=stored_marks.ending_numbers,
    )


# Key signatures, in both directions


def stored_key_signature_from_key_signature(
    key_signature: KeySignature | None,
) -> StoredKeySignature | None:
    """Convert a printed key signature, or its absence, to its stored model."""
    if key_signature is None:
        return None
    return StoredKeySignature(fifths=key_signature.fifths)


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


def _stored_jump_marks_from_jump_marks(jump_marks: JumpMarks) -> StoredJumpMarks | None:
    if jump_marks == NO_JUMP_MARKS:
        return None
    return StoredJumpMarks(
        has_segno=jump_marks.has_segno,
        starts_coda=jump_marks.starts_coda,
        leaves_for_coda=jump_marks.leaves_for_coda,
        ends_at_fine=jump_marks.ends_at_fine,
        jump=jump_marks.jump,
    )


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
