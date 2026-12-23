"""Small scores of one or two parts, for tests of part sheets."""

from dataclasses import dataclass

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import element_id_from_text
from app.domain.score.events import Note
from app.domain.score.measure import Measure, Voice
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import BoundingBox, Provenance
from app.domain.score.score import Part, Score

QUARTER = Duration(note_value=NoteValue.QUARTER)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartNotes:
    """A part by its name and the steps of its quarter notes, one string per measure."""

    part_id: str
    name: str
    measures: tuple[str, ...]


def score_of_parts(*parts: PartNotes, separate_places: bool = False) -> Score:
    """A score with the given parts, all notes quarters in octave 4.

    With `separate_places` every part is read at its own height of the page; else all parts
    share one box, as a unison copied from one staff does.
    """
    return Score(
        parts=tuple(
            _part(part_notes=part_notes, top=0.1 * (row if separate_places else 1))
            for row, part_notes in enumerate(parts, start=1)
        )
    )


def _part(*, part_notes: PartNotes, top: float) -> Part:
    measures = tuple(
        _measure(element_id=f"{part_notes.part_id}-pg1-m{index + 1}", steps=steps, top=top)
        for index, steps in enumerate(part_notes.measures)
    )
    return Part(
        element_id=element_id_from_text(part_notes.part_id),
        name=part_notes.name,
        measures=measures,
    )


def _measure(*, element_id: str, steps: str, top: float) -> Measure:
    measure_id = element_id
    provenance = Provenance(
        page_number=1,
        bounding_box=BoundingBox(x0=0.1, y0=top, x1=0.2, y1=top + 0.05),
        confidence=0.9,
    )
    notes = tuple(
        Note(
            element_id=element_id_from_text(f"{measure_id}-v1-e{number}"),
            pitch=Pitch(step=Step(step), alteration=0, octave=4),
            duration=QUARTER,
            provenance=provenance,
        )
        for number, step in enumerate(steps, start=1)
    )
    return Measure(
        element_id=element_id_from_text(measure_id),
        index=int(measure_id.rsplit("-m", 1)[1]) - 1,
        voices=(Voice(voice_number=1, events=notes),),
        provenance=provenance,
    )
