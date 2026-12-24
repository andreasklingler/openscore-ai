"""Quarter note chords of two notes for tests, in measure 1 of part P1."""

from dataclasses import replace

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.model.events import (
    Chord,
    Note,
)
from tests.unit.domain.review.rule_checks.score_builders import quarter_note

E4 = Pitch(step=Step.E, alteration=0, octave=4)
G4 = Pitch(step=Step.G, alteration=0, octave=4)


def note(*, element_id: str, pitch: Pitch, tied_to_next: bool = False) -> Note:
    return replace(quarter_note(element_id), pitch=pitch, tied_to_next=tied_to_next)


def chord(*, event_number: int, pitches: tuple[Pitch, Pitch], tied: tuple[bool, bool]) -> Chord:
    first_id = f"P1-pg1-m1-v1-e{event_number}-n1"
    second_id = f"P1-pg1-m1-v1-e{event_number}-n2"
    return Chord(
        notes=(
            note(element_id=first_id, pitch=pitches[0], tied_to_next=tied[0]),
            note(element_id=second_id, pitch=pitches[1], tied_to_next=tied[1]),
        )
    )
