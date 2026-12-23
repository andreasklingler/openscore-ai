from dataclasses import replace

from app.domain.part_sheets.comparison import PartComparison, source_disagreements_from_scores
from app.domain.part_sheets.disagreements import DisagreementKind, SourceDisagreement
from app.domain.score.directions import DirectionPlace, RehearsalMark
from app.domain.score.element_id import ElementId
from app.domain.score.events import Note
from app.domain.score.pitch import Step
from app.domain.score.provenance import NoteReading
from app.domain.score.score import Score
from tests.sample_part_scores import PartNotes, score_of_parts


def one_part(*measures: str) -> Score:
    return score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=measures))


def differences(*, score: Score, sheet: Score) -> tuple[SourceDisagreement, ...]:
    comparison = PartComparison(
        score=score, part_id=ElementId("P1"), sheet_score=sheet, sheet_source_number=2
    )
    return source_disagreements_from_scores(comparison)


def step_of(reading: object) -> Step:
    assert isinstance(reading, NoteReading)
    return reading.pitch.step


def test_equal_music_has_no_differences() -> None:
    assert differences(score=one_part("CDEF", "GA"), sheet=one_part("CDEF", "GA")) == ()


def test_a_misread_note_is_reported_with_both_readings() -> None:
    (difference,) = differences(score=one_part("CDEF"), sheet=one_part("CDGF"))

    assert difference.kind is DisagreementKind.DIFFERENT_EVENT
    assert difference.score_element_id == "P1-pg1-m1-v1-e3"
    assert step_of(difference.score_reading) is Step.E
    assert step_of(difference.sheet_reading) is Step.G


def test_a_missed_note_names_the_note_it_follows() -> None:
    (difference,) = differences(score=one_part("CDF"), sheet=one_part("CDEF"))

    assert difference.kind is DisagreementKind.EVENT_MISSING_IN_SCORE
    assert difference.previous_element_id == "P1-pg1-m1-v1-e2"
    assert step_of(difference.sheet_reading) is Step.E


def test_a_note_too_many_is_reported() -> None:
    (difference,) = differences(score=one_part("CDEF"), sheet=one_part("CDF"))

    assert difference.kind is DisagreementKind.EVENT_MISSING_IN_SHEET
    assert difference.score_element_id == "P1-pg1-m1-v1-e3"


def test_a_bar_missing_in_the_sheet_does_not_shift_the_later_ones() -> None:
    (difference,) = differences(
        score=one_part("CDEF", "GABC", "EEFF"), sheet=one_part("CDEF", "EEFF")
    )

    assert difference.kind is DisagreementKind.MEASURE_MISSING_IN_SHEET
    assert difference.measure_id == "P1-pg1-m2"


def test_a_bar_missing_in_the_score_is_placed_after_the_bar_before_it() -> None:
    (difference,) = differences(
        score=one_part("CDEF", "EEFF"), sheet=one_part("CDEF", "GABC", "EEFF")
    )

    assert difference.kind is DisagreementKind.MEASURE_MISSING_IN_SCORE
    assert difference.measure_id == "P1-pg1-m1"


def test_a_rest_bar_the_sheet_lacks_is_not_reported() -> None:
    assert differences(score=one_part("CDEF", ""), sheet=one_part("CDEF")) == ()


def with_mark(score: Score, *, measure_index: int) -> Score:
    part = score.parts[0]
    mark = RehearsalMark(place=DirectionPlace(), text="A")
    measures = tuple(
        replace(measure, directions=(mark,)) if index == measure_index else measure
        for index, measure in enumerate(part.measures)
    )
    return replace(score, parts=(replace(part, measures=measures),))


def test_rehearsal_marks_hold_the_bars_together() -> None:
    score = with_mark(one_part("CDEF", "CDEF"), measure_index=1)
    sheet = with_mark(one_part("CDEF", "CDEF", "CDEF"), measure_index=2)

    (difference,) = differences(score=score, sheet=sheet)

    assert difference.kind is DisagreementKind.MEASURE_MISSING_IN_SCORE


def test_a_sheet_written_an_octave_away_agrees() -> None:
    sheet = one_part("CDEF")
    part = sheet.parts[0]
    measure = part.measures[0]
    voice = measure.voices[0]
    lower = tuple(
        replace(event, pitch=replace(event.pitch, octave=3))
        for event in voice.events
        if isinstance(event, Note)
    )
    lowered = replace(measure, voices=(replace(voice, events=lower),))
    sheet = replace(sheet, parts=(replace(part, measures=(lowered,)),))

    assert differences(score=one_part("CDEF"), sheet=sheet) == ()


def test_a_part_the_score_no_longer_has_gives_nothing() -> None:
    comparison = PartComparison(
        score=one_part("CDEF"),
        part_id=ElementId("P9"),
        sheet_score=one_part("GGGG"),
        sheet_source_number=2,
    )

    assert source_disagreements_from_scores(comparison) == ()
