from dataclasses import replace

from app.domain.review.comparisons.twin_check import find_twin_passage_issues
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, Provenance
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score

QUARTER = Duration(note_value=NoteValue.QUARTER)


def _note(*, element_id: str, name: str, row: int) -> Note:
    """A quarter note such as `C4`; its box differs for every row, bar and beat."""
    _, measure_number, beat = element_id.split("-")
    left = int(measure_number[1:]) * 0.05 + int(beat[1:]) * 0.01
    box = BoundingBox(x0=left, y0=row * 0.1, x1=left + 0.01, y1=row * 0.1 + 0.05)
    return Note(
        element_id=element_id_from_text(element_id),
        pitch=Pitch(
            step=Step(name[0]), alteration=name.count("#") - name.count("b"), octave=int(name[-1])
        ),
        duration=QUARTER,
        provenance=Provenance(page_number=1, bounding_box=box, confidence=0.9),
    )


def _part(part_id: str, *bars: str, row: int) -> Part:
    """A part in 4/4 written on its own row of the page; each bar is four quarter notes."""
    measures: list[Measure] = []
    for index, bar in enumerate(bars):
        events = tuple(
            _note(element_id=f"{part_id}-m{index + 1}-e{number}", name=name, row=row)
            for number, name in enumerate(bar.split(), start=1)
        )
        measures.append(
            Measure(
                element_id=element_id_from_text(f"{part_id}-m{index + 1}"),
                index=index,
                printed_time_signature=TimeSignature(beats=4, beat_unit=4) if index == 0 else None,
                voices=(Voice(voice_number=1, events=events),),
                provenance=_note(element_id=f"{part_id}-m1-e1", name="C4", row=row).provenance,
            )
        )
    return Part(element_id=element_id_from_text(part_id), name=part_id, measures=tuple(measures))


def _doubts(*parts: Part) -> dict[str, str]:
    """The doubted notes and what is offered for each."""
    issues = find_twin_passage_issues(Score(parts=parts))
    return {str(issue.target_id): issue.offered_fixes()[0].description for issue in issues}


MELODY = ("D4 D4 E4 F4", "G4 A4 A4 D4")
ONE_STEP_OFF = ("D4 C4 E4 F4", "G4 A4 A4 D4")


def test_two_voices_that_differ_in_a_note_are_both_doubted() -> None:
    doubts = _doubts(_part("P1", *ONE_STEP_OFF, row=1), _part("P2", *MELODY, row=2))

    assert doubts == {"P1-m1-e2": "Change to D4", "P2-m1-e2": "Change to C4"}


def test_the_voice_that_two_others_speak_against_is_doubted_alone() -> None:
    doubts = _doubts(
        _part("P1", *ONE_STEP_OFF, row=1),
        _part("P2", *MELODY, row=2),
        _part("P3", *MELODY, row=3),
    )

    assert doubts == {"P1-m1-e2": "Change to D4"}


def test_a_repeated_passage_decides_between_two_voices() -> None:
    upper = _part("P1", *MELODY, "D4 C4 E4 F4", "G4 A4 A4 D4", row=1)
    lower = _part("P2", *MELODY, *MELODY, row=2)

    assert _doubts(upper, lower) == {"P1-m3-e2": "Change to D4"}


def test_a_voice_that_moves_in_thirds_is_no_twin() -> None:
    thirds = ("F4 F4 G4 A4", "B4 C5 C5 F4")

    assert _doubts(_part("P1", *MELODY, row=1), _part("P2", *thirds, row=2)) == {}


def test_a_single_bar_is_too_short_to_be_a_passage() -> None:
    first = _part("P1", ONE_STEP_OFF[0], row=1)
    second = _part("P2", MELODY[0], row=2)

    assert _doubts(first, second) == {}


def test_a_note_read_once_and_copied_into_two_parts_speaks_once() -> None:
    copied = _part("P2", *MELODY, row=2)
    other_copy = _part("P3", *MELODY, row=2)

    doubts = _doubts(_part("P1", *ONE_STEP_OFF, row=1), copied, other_copy)

    assert set(doubts) == {"P1-m1-e2", "P2-m1-e2", "P3-m1-e2"}


def test_the_offered_note_carries_the_accidental_of_its_twin() -> None:
    plain = _part("P1", "D4 D4 E4 E4", "G4 A4 A4 D4", row=1)
    sharpened = _part("P2", "D4 D4 E4 F#4", "G4 A4 A4 D4", row=2)

    assert _doubts(plain, sharpened)["P1-m1-e4"] == "Change to F#4"


def test_the_offered_note_is_the_written_one_of_a_transposing_part() -> None:
    in_b_flat = replace(
        _part("P1", "E4 D4 F#4 G4", "A4 B4 B4 E4", row=1),
        instrument=Instrument.TRUMPET,
        transposition=Transposition(diatonic_steps=-1, semitones=-2),
    )
    concert = _part("P2", *MELODY, row=2)

    assert _doubts(in_b_flat, concert)["P1-m1-e2"] == "Change to E4"


def test_a_transposing_twin_without_a_key_signature_offers_no_extra_accidental() -> None:
    # Written in C for B flat, the trumpet sounds in B flat major like the concert part's key.
    in_b_flat = replace(
        _part("P1", "E4 E4 F4 F4", "A4 B4 B4 E4", row=1),
        instrument=Instrument.TRUMPET,
        transposition=Transposition(diatonic_steps=-1, semitones=-2),
    )
    concert = _part("P2", "D4 C4 Eb4 Eb4", "G4 A4 A4 D4", row=2)
    first_bar = replace(concert.measures[0], printed_key_signature=KeySignature(fifths=-2))
    concert = replace(concert, measures=(first_bar, *concert.measures[1:]))

    assert _doubts(concert, in_b_flat)["P2-m1-e2"] == "Change to D4"
