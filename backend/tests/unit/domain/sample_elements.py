"""Small, valid score elements for tests. Each test overrides only the field it is about."""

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
from app.domain.score.basics.provenance import (
    BoundingBox,
    Provenance,
)
from app.domain.score.model.events import (
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)

QUARTER = Duration(note_value=NoteValue.QUARTER)
MIDDLE_C = Pitch(step=Step.C, alteration=0, octave=4)


def sample_provenance() -> Provenance:
    bounding_box = BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)
    return Provenance(page_number=1, bounding_box=bounding_box, confidence=0.9)


def sample_note(element_id: str) -> Note:
    return Note(
        element_id=element_id_from_text(element_id),
        pitch=MIDDLE_C,
        duration=QUARTER,
        provenance=sample_provenance(),
    )


def sample_rest(element_id: str) -> Rest:
    return Rest(
        element_id=element_id_from_text(element_id),
        duration=QUARTER,
        provenance=sample_provenance(),
    )


def sample_voice(element_id_of_note: str) -> Voice:
    note = sample_note(element_id_of_note)
    return Voice(voice_number=1, events=(note,))


def sample_measure(*, element_id: str, index: int) -> Measure:
    voice = sample_voice(f"{element_id}-v1-e1")
    return Measure(
        element_id=element_id_from_text(element_id),
        index=index,
        voices=(voice,),
        provenance=sample_provenance(),
    )
