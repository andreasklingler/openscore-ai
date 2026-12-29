"""Small scores to place into each other: every bar holds the notes it is given by name."""

from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score
from tests.unit.domain.sample_elements import sample_note, sample_provenance


@dataclass(frozen=True, slots=True, kw_only=True)
class Bar:
    """The notes of one bar as step letters, such as "CDE", and where it is printed."""

    steps: str
    page_number: int = 1
    printed_number: str | None = None


def _measure(*, part_id: str, index: int, bar: Bar) -> Measure:
    measure_id = f"{part_id}-pg{bar.page_number}-m{index + 1}"
    provenance = replace(sample_provenance(), page_number=bar.page_number)
    notes = tuple(
        replace(
            sample_note(f"{measure_id}-v1-e{number}"),
            pitch=Pitch(step=Step(step), alteration=0, octave=4),
            provenance=provenance,
        )
        for number, step in enumerate(bar.steps, start=1)
    )
    return Measure(
        element_id=element_id_from_text(measure_id),
        index=index,
        printed_number=bar.printed_number,
        voices=(Voice(voice_number=1, events=notes),),
        provenance=provenance,
    )


def score_of_parts(*bars_of_parts: tuple[Bar, ...]) -> Score:
    """A score with the parts P1, P2, ... that hold the given bars."""
    parts: list[Part] = []
    for number, bars in enumerate(bars_of_parts, start=1):
        part_id = f"P{number}"
        measures = tuple(
            _measure(part_id=part_id, index=index, bar=bar) for index, bar in enumerate(bars)
        )
        parts.append(
            Part(element_id=element_id_from_text(part_id), name=part_id, measures=measures)
        )
    return Score(parts=tuple(parts))
