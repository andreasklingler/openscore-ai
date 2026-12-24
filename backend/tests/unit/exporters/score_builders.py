"""Short ways to build small single-part scores for exporter tests."""

from dataclasses import replace

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.model.events import (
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
from tests.unit.domain.sample_elements import sample_measure, sample_note, sample_rest

HALF = Duration(note_value=NoteValue.HALF)
QUARTER = Duration(note_value=NoteValue.QUARTER)
DOTTED_QUARTER = Duration(note_value=NoteValue.QUARTER, dots=1)
EIGHTH = Duration(note_value=NoteValue.EIGHTH)
WHOLE = Duration(note_value=NoteValue.WHOLE)


def pitch(*, step: Step, octave: int, alteration: int = 0) -> Pitch:
    return Pitch(step=step, alteration=alteration, octave=octave)


C4 = pitch(step=Step.C, octave=4)
D4 = pitch(step=Step.D, octave=4)
E4 = pitch(step=Step.E, octave=4)
F4 = pitch(step=Step.F, octave=4)
F_SHARP_4 = pitch(step=Step.F, octave=4, alteration=1)
G4 = pitch(step=Step.G, octave=4)
B_FLAT_4 = pitch(step=Step.B, octave=4, alteration=-1)


def note_of(*, element_id: str, pitch: Pitch, duration: Duration = QUARTER) -> Note:
    return replace(sample_note(element_id), pitch=pitch, duration=duration)


def tied_note_of(*, element_id: str, pitch: Pitch, duration: Duration = QUARTER) -> Note:
    untied_note = note_of(element_id=element_id, pitch=pitch, duration=duration)
    return replace(untied_note, tied_to_next=True)


def rest_of(*, element_id: str, duration: Duration = QUARTER) -> Rest:
    return replace(sample_rest(element_id), duration=duration)


def full_measure_rest_of(element_id: str) -> Rest:
    return replace(sample_rest(element_id), duration=WHOLE, is_full_measure=True)


def measure_of(*, index: int, events: tuple[Event, ...]) -> Measure:
    """A measure `P1-pg1-m<index + 1>` with one voice holding `events`."""
    element_id = f"P1-pg1-m{index + 1}"
    voice = Voice(voice_number=1, events=events)
    return replace(sample_measure(element_id=element_id, index=index), voices=(voice,))


def score_of(measures: tuple[Measure, ...]) -> Score:
    part = Part(element_id=element_id_from_text("P1"), name="Soprano", measures=measures)
    return Score(parts=(part,))
