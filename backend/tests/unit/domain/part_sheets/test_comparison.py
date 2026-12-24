from dataclasses import replace

import pytest

from app.domain.part_sheets.comparison import (
    PartComparison,
    source_disagreements_from_scores,
)
from app.domain.part_sheets.disagreements import (
    DisagreementKind,
    SourceDisagreement,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
    ProvenanceOrigin,
)
from app.domain.score.marks.directions import (
    DirectionPlace,
    RehearsalMark,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.score.model.score import (
    Score,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts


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
    return replace(score, parts=(replace(part, measures=measures), *score.parts[1:]))


def test_rehearsal_marks_hold_the_bars_together() -> None:
    score = with_mark(one_part("CDEF", "CDEF"), measure_index=1)
    sheet = with_mark(one_part("CDEF", "CDEF", "CDEF"), measure_index=2)

    (difference,) = differences(score=score, sheet=sheet)

    assert difference.kind is DisagreementKind.MEASURE_MISSING_AT_START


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


def shared_staff(*, upper: str, lower: str, lower_octave: int = 3) -> Score:
    """One part whose staff two singers share."""
    score = one_part(upper)
    part = score.parts[0]
    measure = part.measures[0]
    below = tuple(
        replace(
            event,
            element_id=ElementId(event.element_id.replace("-v1-", "-v2-")),
            pitch=replace(event.pitch, octave=lower_octave),
        )
        for event in one_part(lower).parts[0].measures[0].voices[0].events
        if isinstance(event, Note)
    )
    voices = (*measure.voices, Voice(voice_number=2, events=below))
    measure = replace(measure, voices=voices)
    return replace(score, parts=(replace(part, measures=(measure,)),))


@pytest.mark.parametrize("sheet_steps", ["CCFF", "GGAA"])
def test_a_sheet_is_compared_with_its_own_voice_of_a_shared_staff(sheet_steps: str) -> None:
    score = shared_staff(upper="GGAA", lower="CCFF")

    assert differences(score=score, sheet=one_part(sheet_steps)) == ()


def test_a_unison_bar_names_the_voice_it_has() -> None:
    score = shared_staff(upper="GGAA", lower="CCFF", lower_octave=4)
    part = score.parts[0]
    unison = one_part("CCFF", "CD").parts[0].measures[1]
    score = replace(score, parts=(replace(part, measures=(*part.measures, unison)),))

    (difference,) = differences(score=score, sheet=one_part("CCFF", "CDE"))

    assert difference.voice_number == 1


def test_a_run_of_bars_the_sheet_lacks_is_one_difference() -> None:
    (difference,) = differences(
        score=one_part("CDEF", "GABC", "BAGF", "EEFF"), sheet=one_part("CDEF", "EEFF")
    )

    assert difference.kind is DisagreementKind.MEASURE_MISSING_IN_SHEET
    assert difference.measure_id == "P1-pg1-m2"


def test_a_mark_above_another_part_holds_the_bars_together() -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("GGGG", "GGGG")),
        PartNotes(part_id="P2", name="Alto", measures=("CDEF", "CDEF")),
    )
    score = with_mark(score, measure_index=1)
    comparison = PartComparison(
        score=score,
        part_id=ElementId("P2"),
        sheet_score=with_mark(one_part("CDEF", "CDEF", "CDEF"), measure_index=2),
        sheet_source_number=2,
    )

    (difference,) = source_disagreements_from_scores(comparison)

    assert difference.measure_id == "P2-pg1-m1"


def with_numbers(score: Score, *numbers: str) -> Score:
    part = score.parts[0]
    measures = tuple(
        replace(measure, printed_number=number or None)
        for measure, number in zip(part.measures, numbers, strict=True)
    )
    return replace(score, parts=(replace(part, measures=measures),))


def test_printed_measure_numbers_hold_the_bars_together() -> None:
    score = with_numbers(one_part("CDEF", "CDEF"), "", "9")
    sheet = with_numbers(one_part("CDEF", "CDEF", "CDEF"), "", "", "9")

    (difference,) = differences(score=score, sheet=sheet)

    assert difference.kind is DisagreementKind.MEASURE_MISSING_AT_START


def test_a_padded_sheet_bar_says_nothing() -> None:
    sheet = one_part("GGGG")
    part = sheet.parts[0]
    measure = part.measures[0]
    provenance = replace(measure.provenance, origin=ProvenanceOrigin.PADDED, confidence=0.0)
    measure = replace(measure, provenance=provenance)
    sheet = replace(sheet, parts=(replace(part, measures=(measure,)),))

    assert differences(score=one_part("CDEF"), sheet=sheet) == ()


def test_a_score_going_on_past_the_sheet_is_one_difference_despite_rest_bars() -> None:
    score = one_part("CDEF", "GABC", "BAGF", "", "EEFF", "", "DDCC")

    (difference,) = differences(score=score, sheet=one_part("CDEF", "GABC"))

    assert difference.kind is DisagreementKind.MEASURE_MISSING_IN_SHEET
    assert difference.measure_id == "P1-pg1-m3"


def test_a_sheet_going_on_past_the_score_keeps_its_surplus_at_the_end() -> None:
    # The last score bar is misread; a bar far down the sheet happens to share one note with it.
    score = one_part("CDEF", "GABC", "BAGF")
    sheet = one_part("CDEF", "GABC", "DDDD", "EEEE", "EEEE", "EEEE", "BCCC")

    found = differences(score=score, sheet=sheet)

    assert [difference.kind for difference in found] == [
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.MEASURE_MISSING_IN_SCORE,
    ]


def test_a_longer_score_keeps_its_surplus_at_the_end() -> None:
    score = one_part("CDEF", "GABC", "DDDD", "EEEE", "EEEE", "EEEE", "BCCC")

    found = differences(score=score, sheet=one_part("CDEF", "GABC", "BAGF"))

    assert [difference.kind for difference in found] == [
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.DIFFERENT_EVENT,
        DisagreementKind.MEASURE_MISSING_IN_SHEET,
    ]


def test_a_longer_score_keeps_its_surplus_at_the_start() -> None:
    score = one_part("BCCC", "EEEE", "EEEE", "EEEE", "DDDD", "CDEF", "GABC")

    found = differences(score=score, sheet=one_part("BAGF", "CDEF", "GABC"))

    assert found[0].kind is DisagreementKind.MEASURE_MISSING_IN_SHEET
    assert found[0].measure_id == "P1-pg1-m1"
    assert {difference.measure_id for difference in found[1:]} == {"P1-pg1-m5"}
