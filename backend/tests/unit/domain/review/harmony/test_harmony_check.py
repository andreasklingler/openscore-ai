from dataclasses import replace

import pytest

from app.domain.review.harmony.findings import (
    HarmonyFindingKind,
)
from app.domain.review.harmony.harmony_check import (
    find_harmony_findings,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    KeySignature,
    TimeSignature,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.model.events import (
    Chord,
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.sample_elements import sample_provenance

WHOLE = Duration(note_value=NoteValue.WHOLE)
QUARTER = Duration(note_value=NoteValue.QUARTER)
HALF = Duration(note_value=NoteValue.HALF)


def _part(part_id: str, *notes: tuple[str, Duration]) -> Part:
    """A one-measure part in 4/4 whose notes are given as `C4`, `F#4` and so on."""
    events = tuple(
        Note(
            element_id=element_id_from_text(f"{part_id}-m1-e{number}"),
            pitch=_pitch(name),
            duration=duration,
            provenance=sample_provenance(),
        )
        for number, (name, duration) in enumerate(notes, start=1)
    )
    measure = Measure(
        element_id=element_id_from_text(f"{part_id}-m1"),
        index=0,
        printed_time_signature=TimeSignature(beats=4, beat_unit=4),
        voices=(Voice(voice_number=1, events=events),),
        provenance=sample_provenance(),
    )
    return Part(element_id=element_id_from_text(part_id), name=part_id, measures=(measure,))


def _with_chord_on_third_beat(part: Part, *, pitch_names: tuple[str, str]) -> Part:
    measure = part.measures[0]
    voice = measure.voices[0]
    third = voice.events[2]
    assert isinstance(third, Note)
    chord = Chord(
        notes=tuple(
            replace(
                third,
                element_id=element_id_from_text(f"{third.element_id}-{name}"),
                pitch=_pitch(name),
            )
            for name in pitch_names
        )
    )
    events = (*voice.events[:2], chord, *voice.events[3:])
    changed = replace(measure, voices=(replace(voice, events=events),))
    return replace(part, measures=(changed,))


def _in_key(part: Part, *, fifths: int) -> Part:
    measure = replace(part.measures[0], printed_key_signature=KeySignature(fifths=fifths))
    return replace(part, measures=(measure,))


def _pitch(name: str) -> Pitch:
    alteration = {"#": 1, "b": -1}.get(name[1], 0)
    return Pitch(step=Step(name[0]), alteration=alteration, octave=int(name[-1]))


def _suspects(
    *parts: Part, kind: HarmonyFindingKind = HarmonyFindingKind.OUTSIDE_CHORD
) -> list[str]:
    findings = find_harmony_findings(Score(parts=parts))
    return [str(finding.element_id) for finding in findings if finding.kind is kind]


def test_a_note_outside_the_chord_is_reported() -> None:
    parts = (
        _part("P1", ("C5", WHOLE)),
        _part("P2", ("E4", WHOLE)),
        _part("P3", ("G4", WHOLE)),
        _part("P4", ("F3", WHOLE)),
    )

    assert _suspects(*parts) == ["P4-m1-e1"]


def test_a_chord_across_parts_is_not_reported() -> None:
    assert _suspects(_part("P1", ("E4", WHOLE)), _part("P2", ("C3", WHOLE))) == []


def test_a_passing_note_is_not_reported() -> None:
    melody = _part("P1", ("E4", QUARTER), ("F4", QUARTER), ("G4", HALF))
    chord = (_part("P2", ("C4", WHOLE)), _part("P3", ("G3", WHOLE)), _part("P4", ("E3", WHOLE)))

    assert _suspects(melody, *chord) == []


def test_a_note_leapt_to_outside_the_chord_is_reported() -> None:
    melody = _part("P1", ("C5", QUARTER), ("F4", QUARTER), ("G4", HALF))
    chord = (_part("P2", ("C4", WHOLE)), _part("P3", ("G3", WHOLE)), _part("P4", ("E3", WHOLE)))

    assert _suspects(melody, *chord) == ["P1-m1-e2"]


def test_a_note_held_into_a_new_chord_that_steps_down_is_not_reported() -> None:
    moving = _part("P2", ("A3", QUARTER), ("G3", QUARTER), ("G3", HALF))
    bass = _part("P3", ("D3", QUARTER), ("C3", QUARTER), ("C3", HALF))
    resolving = _part("P1", ("F4", HALF), ("E4", HALF))

    assert _suspects(resolving, moving, bass) == []


def test_a_transposing_part_is_compared_by_what_sounds() -> None:
    written_d = replace(
        _part("P1", ("D4", WHOLE)),
        instrument=Instrument.CLARINET,
        transposition=Transposition(diatonic_steps=-1, semitones=-2),
    )
    chord = (_part("P2", ("E4", WHOLE)), _part("P3", ("G3", WHOLE)))

    assert _suspects(written_d, *chord) == []


def test_a_part_with_unknown_transposition_is_left_out() -> None:
    horn = replace(_part("P1", ("C#4", WHOLE)), instrument=Instrument.HORN)

    assert _suspects(horn, _part("P2", ("C4", WHOLE)), _part("P3", ("E4", WHOLE))) == []


def test_a_bar_that_does_not_add_up_is_left_out() -> None:
    short = _part("P1", ("C#4", HALF))

    assert _suspects(short, _part("P2", ("C4", WHOLE)), _part("P3", ("E4", WHOLE))) == []


def test_the_one_differing_note_of_doubled_parts_is_reported_in_both() -> None:
    flute = _part("P1", ("C5", QUARTER), ("D5", QUARTER), ("E5", QUARTER), ("F5", QUARTER))
    alto = _part("P2", ("C4", QUARTER), ("D4", QUARTER), ("F4", QUARTER), ("F4", QUARTER))

    suspects = _suspects(flute, alto, kind=HarmonyFindingKind.DOUBLING_DIFFERS)

    assert suspects == ["P1-m1-e3", "P2-m1-e3"]


@pytest.mark.parametrize(("fifths", "name"), [(0, "F#4"), (-1, "B4"), (2, "C4")])
def test_an_accidental_no_other_part_has_is_reported(fifths: int, name: str) -> None:
    part = _in_key(_part("P1", (name, WHOLE)), fifths=fifths)

    assert _suspects(part, kind=HarmonyFindingKind.OUTSIDE_KEY) == ["P1-m1-e1"]


@pytest.mark.parametrize(("fifths", "name"), [(1, "F#4"), (-1, "Bb4"), (2, "C#4")])
def test_a_note_of_the_key_is_not_reported(fifths: int, name: str) -> None:
    part = _in_key(_part("P1", (name, WHOLE)), fifths=fifths)

    assert _suspects(part, kind=HarmonyFindingKind.OUTSIDE_KEY) == []


def test_an_accidental_two_parts_share_is_not_reported() -> None:
    upper = _in_key(_part("P1", ("F#4", WHOLE)), fifths=0)
    lower = _in_key(_part("P2", ("F#3", WHOLE)), fifths=0)

    assert _suspects(upper, lower, kind=HarmonyFindingKind.OUTSIDE_KEY) == []


@pytest.mark.parametrize("name", ["B4", "D5"])
def test_a_seventh_or_more_than_an_octave_is_an_unusual_leap(name: str) -> None:
    part = _part("P1", ("C4", HALF), (name, HALF))

    assert _suspects(part, kind=HarmonyFindingKind.UNUSUAL_LEAP) == ["P1-m1-e2"]


def test_an_octave_is_a_usual_leap() -> None:
    part = _part("P1", ("C4", HALF), ("C5", HALF))

    assert _suspects(part, kind=HarmonyFindingKind.UNUSUAL_LEAP) == []


@pytest.mark.parametrize("order", [("C4", "E4"), ("E4", "C4")])
def test_a_chord_in_a_doubled_part_is_not_compared(order: tuple[str, str]) -> None:
    upper = _part("P1", ("C5", QUARTER), ("D5", QUARTER), ("C5", QUARTER), ("F5", QUARTER))
    lower = _part("P2", ("C4", QUARTER), ("D4", QUARTER), ("C4", QUARTER), ("F4", QUARTER))
    lower = _with_chord_on_third_beat(lower, pitch_names=order)

    assert _suspects(upper, lower, kind=HarmonyFindingKind.DOUBLING_DIFFERS) == []


def test_parts_that_differ_twice_are_not_taken_as_doubled() -> None:
    upper = _part("P1", ("C5", QUARTER), ("D5", QUARTER), ("E5", QUARTER), ("F5", QUARTER))
    lower = _part("P2", ("C4", QUARTER), ("E4", QUARTER), ("F4", QUARTER), ("F4", QUARTER))

    assert _suspects(upper, lower, kind=HarmonyFindingKind.DOUBLING_DIFFERS) == []


def test_a_suspension_tied_before_it_steps_down_is_not_reported() -> None:
    suspension = _part("P1", ("F4", HALF), ("F4", QUARTER), ("E4", QUARTER))
    moving = _part("P2", ("A3", QUARTER), ("G3", QUARTER), ("G3", HALF))
    bass = _part("P3", ("D3", QUARTER), ("C3", QUARTER), ("C3", HALF))

    assert _suspects(suspension, moving, bass) == []


def test_a_leap_is_not_counted_across_a_bar_without_the_voice() -> None:
    part = _part("P1", ("C4", WHOLE))
    first = part.measures[0]
    other_voice = replace(first.voices[0], voice_number=2)
    empty_middle = replace(
        first,
        element_id=element_id_from_text("P1-m2"),
        index=1,
        voices=(replace(other_voice, events=()),),
    )
    high_note = _part("P9", ("B5", WHOLE)).measures[0].voices[0]
    last = replace(first, element_id=element_id_from_text("P1-m3"), index=2, voices=(high_note,))
    gapped = replace(part, measures=(first, empty_middle, last))

    assert _suspects(gapped, kind=HarmonyFindingKind.UNUSUAL_LEAP) == []
