"""Small builders for rule check tests: one-part scores made of a few measures.

Every builder gives valid defaults (treble clef, 4/4, confidence 0.9, page 1); a test changes
only the fields it is about, with `dataclasses.replace`.
"""

from dataclasses import replace

from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    Provenance,
)
from app.domain.score.basics.signatures import (
    Clef,
    StaffClef,
    TimeSignature,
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
from tests.unit.domain.sample_elements import MIDDLE_C, QUARTER

FOUR_FOUR = TimeSignature(beats=4, beat_unit=4)
TREBLE_ON_STAFF_1 = StaffClef(staff_number=1, clef=Clef.TREBLE)


def provenance_on_page(page_number: int) -> Provenance:
    bounding_box = BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)
    return Provenance(page_number=page_number, bounding_box=bounding_box, confidence=0.9)


def quarter_note(element_id: str) -> Note:
    return Note(
        element_id=element_id_from_text(element_id),
        pitch=MIDDLE_C,
        duration=QUARTER,
        provenance=provenance_on_page(1),
    )


def quarter_rest(element_id: str) -> Rest:
    return Rest(
        element_id=element_id_from_text(element_id),
        duration=QUARTER,
        provenance=provenance_on_page(1),
    )


def four_quarter_notes(measure_id: str) -> tuple[Event, ...]:
    return tuple(quarter_note(f"{measure_id}-v1-e{number}") for number in range(1, 5))


def measure_with_events(*, index: int, events: tuple[Event, ...]) -> Measure:
    """A measure on page 1 with one voice; only the first measure prints 4/4 and a treble clef."""
    is_first_measure = index == 0
    return Measure(
        element_id=element_id_from_text(f"P1-pg1-m{index + 1}"),
        index=index,
        printed_time_signature=FOUR_FOUR if is_first_measure else None,
        printed_clefs=(TREBLE_ON_STAFF_1,) if is_first_measure else (),
        voices=(Voice(voice_number=1, events=events),),
        provenance=provenance_on_page(1),
    )


def full_measure(index: int) -> Measure:
    """A measure of four quarter notes, which fits 4/4."""
    events = four_quarter_notes(f"P1-pg1-m{index + 1}")
    return measure_with_events(index=index, events=events)


def measure_on_page(*, measure: Measure, page_number: int) -> Measure:
    """Move a measure and its events to another page."""
    page_provenance = replace(measure.provenance, page_number=page_number)
    moved_voices = tuple(
        _voice_on_page(voice=voice, page_number=page_number) for voice in measure.voices
    )
    return replace(measure, provenance=page_provenance, voices=moved_voices)


def _voice_on_page(*, voice: Voice, page_number: int) -> Voice:
    moved_events = tuple(
        _event_on_page(event=event, page_number=page_number) for event in voice.events
    )
    return replace(voice, events=moved_events)


def _event_on_page(*, event: Event, page_number: int) -> Event:
    assert not isinstance(event, Chord)
    page_provenance = replace(event.provenance, page_number=page_number)
    return replace(event, provenance=page_provenance)


def score_of(*measures: Measure) -> Score:
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=measures)
    return Score(parts=(part,))


def context_of(score: Score) -> CheckContext:
    return build_check_context(
        score=score, settings=RuleCheckSettings(), failed_page_numbers=frozenset()
    )


def context_with_failed_pages(*, score: Score, failed_page_numbers: frozenset[int]) -> CheckContext:
    return build_check_context(
        score=score, settings=RuleCheckSettings(), failed_page_numbers=failed_page_numbers
    )
