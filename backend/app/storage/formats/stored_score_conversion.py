"""Conversions between the domain `Score` and the `StoredScore` that is saved as JSON.

The domain constructors check every invariant again when a stored score is turned back into a
`Score`, because data from the database is boundary data. The reading and key signature
conversions are public, because stored score edits contain readings and key signatures too; the
bounding box conversions are public, because stored page layouts contain boxes.
"""

from typing import assert_never

from app.domain.score.basics.duration import Duration
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import (
    BoundingBox,
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.transposition import Transposition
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
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from app.storage.formats.stored_elements import (
    StoredAlternativeReading,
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
    StoredTupletRatio,
)
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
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
    StoredSpanner,
    StoredStaffClef,
    StoredTimeSignature,
    StoredTransposition,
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
    stored_voices = tuple(stored_voice_from_voice(voice) for voice in measure.voices)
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
        repeat_marks=_stored_marks_of_measure(measure.repeat_marks),
        closing_bar_line=measure.closing_bar_line,
        jump_marks=_stored_jump_marks_from_jump_marks(measure.jump_marks),
        provenance=_stored_provenance_from_provenance(measure.provenance),
    )


def stored_place_from_place(place: DirectionPlace) -> StoredDirectionPlace:
    """Convert where a direction stands."""
    return StoredDirectionPlace(
        offset_numerator=place.offset.numerator,
        offset_denominator=place.offset.denominator,
        staff_number=place.staff_number,
    )


def _stored_direction_from_direction(direction: Direction) -> StoredDirection:
    stored_place = stored_place_from_place(direction.place)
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


def stored_voice_from_voice(voice: Voice) -> StoredVoice:
    """Convert one voice of a bar."""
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


# Repeat marks, in both directions


def _stored_marks_of_measure(repeat_marks: RepeatMarks) -> StoredRepeatMarks | None:
    if repeat_marks == NO_REPEAT_MARKS:
        return None
    return stored_repeat_marks_from_repeat_marks(repeat_marks)


def stored_repeat_marks_from_repeat_marks(repeat_marks: RepeatMarks) -> StoredRepeatMarks:
    """Convert repeat signs to their stored model."""
    return StoredRepeatMarks(
        starts_repeat=repeat_marks.starts_repeat,
        ends_repeat=repeat_marks.ends_repeat,
        ending_numbers=repeat_marks.ending_numbers,
    )


# Key signatures, in both directions


def stored_key_signature_from_key_signature(
    key_signature: KeySignature | None,
) -> StoredKeySignature | None:
    """Convert a printed key signature, or its absence, to its stored model."""
    if key_signature is None:
        return None
    return StoredKeySignature(fifths=key_signature.fifths)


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
