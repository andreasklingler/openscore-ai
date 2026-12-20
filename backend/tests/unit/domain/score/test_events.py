import dataclasses

import pytest

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import ElementId
from app.domain.score.events import Rest
from tests.unit.domain.sample_elements import sample_note, sample_provenance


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
