import dataclasses

import pytest

from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.model.events import Chord
from app.domain.shared.validation import InvalidDomainValueError
from tests.unit.domain.sample_elements import sample_note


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
