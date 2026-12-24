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
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.events import (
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

QUARTER = Duration(note_value=NoteValue.QUARTER)
WHOLE = Duration(note_value=NoteValue.WHOLE)


def _pitch(name: str) -> Pitch:
    alteration = {"#": 1, "b": -1}.get(name[1], 0)
    return Pitch(step=Step(name[0]), alteration=alteration, octave=int(name[-1]))


def _part(part_id: str, *bars: str) -> Part:
    """A part in 4/4; each bar is four quarter notes or one whole note, as `C4 D4 E4 F4`."""
    measures: list[Measure] = []
    for index, bar in enumerate(bars):
        names = bar.split()
        duration = WHOLE if len(names) == 1 else QUARTER
        events = tuple(
            Note(
                element_id=element_id_from_text(f"{part_id}-m{index + 1}-e{number}"),
                pitch=_pitch(name),
                duration=duration,
                provenance=sample_provenance(),
            )
            for number, name in enumerate(names, start=1)
        )
        measures.append(
            Measure(
                element_id=element_id_from_text(f"{part_id}-m{index + 1}"),
                index=index,
                printed_time_signature=TimeSignature(beats=4, beat_unit=4) if index == 0 else None,
                voices=(Voice(voice_number=1, events=events),),
                provenance=sample_provenance(),
            )
        )
    return Part(element_id=element_id_from_text(part_id), name=part_id, measures=tuple(measures))


def _suspects(*parts: Part, kind: HarmonyFindingKind) -> list[str]:
    findings = find_harmony_findings(Score(parts=parts))
    return [str(finding.element_id) for finding in findings if finding.kind is kind]


@pytest.mark.parametrize(
    ("bar", "expected"),
    [
        ("F4 B4 B4 B4", ["P1-m1-e2"]),
        ("B4 F4 F4 F4", ["P1-m1-e2"]),
        ("B3 F4 F4 F4", []),
        ("C4 D#4 D#4 D#4", ["P1-m1-e2"]),
        ("B4 F5 F5 F5", []),
        ("C4 F4 F4 F4", []),
    ],
)
def test_only_augmented_intervals_are_reported(bar: str, expected: list[str]) -> None:
    kind = HarmonyFindingKind.AUGMENTED_INTERVAL

    assert _suspects(_part("P1", bar), kind=kind) == expected


@pytest.mark.parametrize(
    ("bar", "expected"),
    [
        ("C5 E5 C5 C5", ["P1-m1-e2"]),
        ("E5 C5 E5 E5", ["P1-m1-e2"]),
        ("C5 D5 C5 C5", []),
        ("C5 E5 G5 G5", []),
        ("C5 G5 C5 C5", []),
    ],
)
def test_a_note_that_jumps_there_and_back_is_reported(bar: str, expected: list[str]) -> None:
    others = (_part("P2", "G4"), _part("P3", "B3"))

    suspects = _suspects(_part("P1", bar), *others, kind=HarmonyFindingKind.STICKS_OUT)

    assert suspects == expected


def test_a_note_does_not_stick_out_without_a_chord_to_compare_with() -> None:
    assert _suspects(_part("P1", "C5 E5 C5 C5"), kind=HarmonyFindingKind.STICKS_OUT) == []


def test_both_notes_are_reported_when_two_bars_differ_in_one() -> None:
    part = _part("P1", "C4 D4 E4 F4", "C4 D4 F4 F4")

    suspects = _suspects(part, kind=HarmonyFindingKind.FIGURE_DIFFERS)

    assert suspects == ["P1-m1-e3", "P1-m2-e3"]


def test_the_bar_that_occurs_less_often_holds_the_suspect() -> None:
    part = _part("P1", "C4 D4 E4 F4", "C4 D4 F4 F4", "C4 D4 E4 F4")

    suspects = _suspects(part, kind=HarmonyFindingKind.FIGURE_DIFFERS)

    assert suspects == ["P1-m2-e3"]


@pytest.mark.parametrize("other_bar", ["C4 D4 A4 F4", "C4 E4 F4 F4", "C4 D4 E4 F4"])
def test_bars_that_differ_otherwise_are_not_reported(other_bar: str) -> None:
    part = _part("P1", "C4 D4 E4 F4", other_bar)

    assert _suspects(part, kind=HarmonyFindingKind.FIGURE_DIFFERS) == []
