import dataclasses

import pytest

from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import MIDDLE_C, QUARTER, sample_note, sample_provenance


def test_note_is_not_tied_by_default() -> None:
    note = sample_note("P1-pg1-m1-v1-e1")

    assert note.tied_to_next is False


def test_rest_is_not_full_measure_by_default() -> None:
    rest = Rest(
        element_id=ElementId("P1-pg1-m1-v1-e1"),
        duration=Duration(note_value=NoteValue.WHOLE),
        provenance=sample_provenance(),
    )

    assert rest.is_full_measure is False


def test_note_cannot_be_changed_in_place() -> None:
    note = sample_note("P1-pg1-m1-v1-e1")

    with pytest.raises(dataclasses.FrozenInstanceError):
        note.tied_to_next = True  # pyright: ignore[reportAttributeAccessIssue] -- the test proves the runtime guard behind this type error.


def test_note_rejects_malformed_element_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        Note(
            element_id=ElementId("1-note"),
            pitch=MIDDLE_C,
            duration=QUARTER,
            provenance=sample_provenance(),
        )


def test_rest_rejects_malformed_element_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        Rest(element_id=ElementId("rest 1"), duration=QUARTER, provenance=sample_provenance())


def test_chord_has_the_duration_its_notes_share() -> None:
    lower_note = sample_note("P1-pg1-m1-v1-e1-n1")
    upper_note = sample_note("P1-pg1-m1-v1-e1-n2")

    chord = Chord(notes=(lower_note, upper_note))

    assert chord.duration == lower_note.duration


def test_chord_rejects_a_single_note() -> None:
    with pytest.raises(InvalidDomainValueError, match="number of notes"):
        Chord(notes=(sample_note("P1-pg1-m1-v1-e1-n1"),))


def test_chord_rejects_two_notes_with_the_same_id() -> None:
    note = sample_note("P1-pg1-m1-v1-e1-n1")

    with pytest.raises(InvalidDomainValueError, match="element ids"):
        Chord(notes=(note, note))


def test_chord_rejects_notes_of_different_durations() -> None:
    lower_note = sample_note("P1-pg1-m1-v1-e1-n1")
    upper_note = dataclasses.replace(
        sample_note("P1-pg1-m1-v1-e1-n2"), duration=Duration(note_value=NoteValue.WHOLE)
    )

    with pytest.raises(InvalidDomainValueError, match="durations"):
        Chord(notes=(lower_note, upper_note))
