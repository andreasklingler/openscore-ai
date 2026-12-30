"""Scores that use every field of the score model, for storage and review tests."""

from dataclasses import replace

from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    NoteReading,
    Provenance,
    ProvenanceOrigin,
    RestReading,
)
from app.domain.score.basics.signatures import Clef, KeySignature, StaffClef, TimeSignature
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.score.marks.spanners import Spanner, SpannerKind
from app.domain.score.model.events import Chord, Note, Rest
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score

DOTTED_HALF = Duration(note_value=NoteValue.HALF, dots=1)
WHOLE = Duration(note_value=NoteValue.WHOLE)
F_SHARP_4 = Pitch(step=Step.F, alteration=1, octave=4)
B_FLAT_3 = Pitch(step=Step.B, alteration=-1, octave=3)


def _provenance(*, page_number: int, confidence: float) -> Provenance:
    bounding_box = BoundingBox(x0=0.125, y0=0.25, x1=0.375, y1=0.5)
    return Provenance(page_number=page_number, bounding_box=bounding_box, confidence=confidence)


def _unsure_note_provenance() -> Provenance:
    note_reading = NoteReading(pitch=B_FLAT_3, duration=DOTTED_HALF, tied_to_next=True)
    rest_reading = RestReading(duration=WHOLE, is_full_measure=True)
    return Provenance(
        page_number=1,
        bounding_box=BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4),
        confidence=0.55,
        alternative_readings=(
            AlternativeReading(reading=note_reading, confidence=0.3),
            AlternativeReading(reading=rest_reading, confidence=0.15),
        ),
    )


def _first_measure(part_id: str) -> Measure:
    note = Note(
        element_id=element_id_from_text(f"{part_id}-pg1-m1-v1-e1"),
        pitch=F_SHARP_4,
        duration=DOTTED_HALF,
        tied_to_next=True,
        provenance=_unsure_note_provenance(),
    )
    voice = Voice(voice_number=1, staff_number=1, events=(note,))
    return Measure(
        element_id=element_id_from_text(f"{part_id}-pg1-m1"),
        index=0,
        printed_number="1",
        printed_time_signature=TimeSignature(beats=3, beat_unit=4),
        printed_key_signature=KeySignature(fifths=2),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE),),
        voices=(voice,),
        provenance=_provenance(page_number=1, confidence=0.9),
    )


def _second_measure(part_id: str) -> Measure:
    rest = Rest(
        element_id=element_id_from_text(f"{part_id}-pg2-m1-v1-e1"),
        duration=WHOLE,
        is_full_measure=True,
        provenance=_provenance(page_number=2, confidence=1.0),
    )
    empty_voice = Voice(voice_number=2, staff_number=2, events=())
    return Measure(
        element_id=element_id_from_text(f"{part_id}-pg2-m1"),
        index=1,
        voices=(Voice(voice_number=1, events=(rest,)), empty_voice),
        provenance=_provenance(page_number=2, confidence=0.8),
    )


def _part(*, part_id: str, name: str) -> Part:
    measures = (_first_measure(part_id), _second_measure(part_id))
    return Part(element_id=element_id_from_text(part_id), name=name, measures=measures)


def score_with_every_field() -> Score:
    """Two parts using every v1 field, including alternatives and an empty voice."""
    soprano = _part(part_id="P1", name="Soprano")
    alto = _part(part_id="P2", name="Alto")
    return Score(title="Ave verum", composer="W. A. Mozart", parts=(soprano, alto))


def score_with_v2_fields() -> Score:
    """One part with a date, a read rest in system 1 and a padded measure in system 2."""
    read_provenance = Provenance(
        page_number=1,
        bounding_box=BoundingBox(x0=0.125, y0=0.25, x1=0.375, y1=0.5),
        confidence=0.75,
        system_number=1,
    )
    padded_provenance = Provenance(
        page_number=1,
        bounding_box=BoundingBox(x0=0.5, y0=0.5, x1=0.75, y1=0.625),
        confidence=1.0,
        system_number=2,
        origin=ProvenanceOrigin.PADDED,
    )
    rest = Rest(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        duration=WHOLE,
        is_full_measure=True,
        provenance=read_provenance,
    )
    read_measure = Measure(
        element_id=element_id_from_text("P1-pg1-m1"),
        index=0,
        voices=(Voice(voice_number=1, events=(rest,)),),
        provenance=read_provenance,
    )
    padded_measure = Measure(
        element_id=element_id_from_text("P1-pg1-m2"),
        index=1,
        voices=(Voice(voice_number=1, events=()),),
        provenance=padded_provenance,
    )
    part = Part(
        element_id=element_id_from_text("P1"),
        name="Soprano",
        measures=(read_measure, padded_measure),
    )
    return Score(title="Ave verum", date_text="Ostern 1891", parts=(part,))


def score_with_voice_and_instrument() -> Score:
    """A soprano part with its voice type and an organ part with its instrument."""
    soprano = replace(_part(part_id="P1", name="Soprano"), voice_type=VoiceType.SOPRANO)
    organ = replace(_part(part_id="P2", name="Orgel"), instrument=Instrument.ORGAN)
    return Score(parts=(soprano, organ))


def smallest_score() -> Score:
    """One part, one measure, one quarter rest; for pinning the stored JSON format."""
    rest = Rest(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        duration=Duration(note_value=NoteValue.QUARTER),
        provenance=_provenance(page_number=1, confidence=0.5),
    )
    measure = Measure(
        element_id=element_id_from_text("P1-pg1-m1"),
        index=0,
        voices=(Voice(voice_number=1, events=(rest,)),),
        provenance=_provenance(page_number=1, confidence=0.5),
    )
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=(measure,))
    return Score(parts=(part,))


def score_with_a_tie_into_a_rest() -> Score:
    """One 2/4 measure: a quarter C4 tied into a quarter rest, so the tie check offers a fix."""
    sure_provenance = _provenance(page_number=1, confidence=0.9)
    tied_note = Note(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        pitch=Pitch(step=Step.C, alteration=0, octave=4),
        duration=Duration(note_value=NoteValue.QUARTER),
        tied_to_next=True,
        provenance=sure_provenance,
    )
    rest = Rest(
        element_id=element_id_from_text("P1-pg1-m1-v1-e2"),
        duration=Duration(note_value=NoteValue.QUARTER),
        provenance=sure_provenance,
    )
    measure = Measure(
        element_id=element_id_from_text("P1-pg1-m1"),
        index=0,
        printed_time_signature=TimeSignature(beats=2, beat_unit=4),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE),),
        voices=(Voice(voice_number=1, events=(tied_note, rest)),),
        provenance=sure_provenance,
    )
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=(measure,))
    return Score(parts=(part,))


def score_with_a_tie_between_two_notes() -> Score:
    """The measure of `score_with_a_tie_into_a_rest` with a second C4 where the rest was."""
    part = score_with_a_tie_into_a_rest().parts[0]
    (measure,) = part.measures
    (voice,) = measure.voices
    tied_note = voice.events[0]
    assert isinstance(tied_note, Note)
    second_note = replace(
        tied_note, element_id=element_id_from_text("P1-pg1-m1-v1-e2"), tied_to_next=False
    )
    tied_voice = replace(voice, events=(tied_note, second_note))
    tied_measure = replace(measure, voices=(tied_voice,))
    return Score(parts=(replace(part, measures=(tied_measure,)),))


def score_with_a_slurred_chord() -> Score:
    """A chord `e1-n1` and `e1-n2` with a slur from its first note to the note after it."""
    part = score_with_a_tie_between_two_notes().parts[0]
    (measure,) = part.measures
    (voice,) = measure.voices
    first, second = voice.events
    assert isinstance(first, Note)
    assert isinstance(second, Note)
    lower = replace(
        first, element_id=element_id_from_text("P1-pg1-m1-v1-e1-n1"), tied_to_next=False
    )
    upper_pitch = Pitch(step=Step.E, alteration=0, octave=4)
    upper_id = element_id_from_text("P1-pg1-m1-v1-e1-n2")
    upper = replace(lower, element_id=upper_id, pitch=upper_pitch)
    chord_voice = replace(voice, events=(Chord(notes=(lower, upper)), second))
    slur = Spanner(
        kind=SpannerKind.SLUR,
        start_element_id=lower.element_id,
        end_element_id=second.element_id,
    )
    chord_measure = replace(measure, voices=(chord_voice,))
    return Score(parts=(replace(part, measures=(chord_measure,), spanners=(slur,)),))


def score_with_a_tie_over_the_bar_line() -> Score:
    """The two tied notes of `score_with_a_tie_between_two_notes`, each in a bar of its own."""
    part = score_with_a_tie_between_two_notes().parts[0]
    (measure,) = part.measures
    (voice,) = measure.voices
    first, second = voice.events
    assert isinstance(second, Note)
    next_note = replace(second, element_id=element_id_from_text("P1-pg1-m2-v1-e1"))
    first_bar = replace(measure, voices=(replace(voice, events=(first,)),))
    second_bar = replace(
        measure,
        element_id=element_id_from_text("P1-pg1-m2"),
        index=1,
        printed_time_signature=None,
        printed_clefs=(),
        voices=(replace(voice, events=(next_note,)),),
    )
    return Score(parts=(replace(part, measures=(first_bar, second_bar)),))


def score_with_a_short_middle_measure() -> Score:
    """Three 4/4 measures of quarter notes; the second one has only three."""
    sure_provenance = _provenance(page_number=1, confidence=0.9)
    measures: list[Measure] = []
    for index, note_count in enumerate((4, 3, 4)):
        notes = tuple(
            Note(
                element_id=element_id_from_text(f"P1-pg1-m{index + 1}-v1-e{number}"),
                pitch=Pitch(step=Step.C, alteration=0, octave=4),
                duration=Duration(note_value=NoteValue.QUARTER),
                provenance=sure_provenance,
            )
            for number in range(1, note_count + 1)
        )
        is_first_measure = index == 0
        measure = Measure(
            element_id=element_id_from_text(f"P1-pg1-m{index + 1}"),
            index=index,
            printed_time_signature=(
                TimeSignature(beats=4, beat_unit=4) if is_first_measure else None
            ),
            printed_clefs=(
                (StaffClef(staff_number=1, clef=Clef.TREBLE),) if is_first_measure else ()
            ),
            voices=(Voice(voice_number=1, events=notes),),
            provenance=sure_provenance,
        )
        measures.append(measure)
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=tuple(measures))
    return Score(parts=(part,))


def two_note_chord() -> Chord:
    """A chord whose upper note is tied and has other readings."""
    lower_note = Note(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1-n1"),
        pitch=B_FLAT_3,
        duration=DOTTED_HALF,
        provenance=_provenance(page_number=1, confidence=0.9),
    )
    upper_note = Note(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1-n2"),
        pitch=F_SHARP_4,
        duration=DOTTED_HALF,
        tied_to_next=True,
        provenance=_unsure_note_provenance(),
    )
    return Chord(notes=(lower_note, upper_note))
