"""The rule checks for slurs, hairpins and rehearsal marks."""

from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.review.rule_checks.structure.rehearsal_order import (
    check_rehearsal_order,
)
from app.domain.review.rule_checks.structure.spanner_ends import (
    check_spanner_ends,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.marks.directions import (
    DirectionPlace,
    RehearsalMark,
)
from app.domain.score.marks.spanners import (
    Spanner,
    SpannerEndKind,
    SpannerKind,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import (
    notes_and_rests_of_event,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.support.sample_scores import score_with_a_short_middle_measure, score_with_every_field

FIRST_NOTE = "P1-pg1-m1-v1-e1"
SECOND_NOTE = "P1-pg1-m1-v1-e2"
SETTINGS = RuleCheckSettings(low_confidence_threshold=0.6, max_ledger_lines=5)


def _context(score: Score) -> CheckContext:
    return build_check_context(score=score, settings=SETTINGS, failed_page_numbers=frozenset())


def _spanner_issues(
    *, start: str, end: str, removed_notes: tuple[str, ...] = ()
) -> tuple[ReviewIssue, ...]:
    """Check a slur; removed notes left the first bar by a correction, but were read."""
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    voice = part.measures[0].voices[0]
    kept_events = tuple(
        event
        for event in voice.events
        for element in notes_and_rests_of_event(event)
        if element.element_id not in removed_notes
    )
    corrected_voice = replace(voice, events=kept_events, events_as_read=voice.events)
    first_measure = replace(part.measures[0], voices=(corrected_voice,))
    spanner = Spanner(
        kind=SpannerKind.SLUR,
        start_element_id=element_id_from_text(start),
        end_element_id=element_id_from_text(end),
    )
    marked_part = replace(part, measures=(first_measure, *part.measures[1:]), spanners=(spanner,))
    return check_spanner_ends(_context(replace(score, parts=(marked_part,))))


def _part_with_rehearsal_marks(part: Part, *texts: str) -> Part:
    """One mark at the start of each of the first measures, in the given order."""
    measures = list(part.measures)
    for measure_index, text in enumerate(texts):
        mark = RehearsalMark(place=DirectionPlace(offset=Fraction(0)), text=text)
        measures[measure_index] = replace(measures[measure_index], directions=(mark,))
    return replace(part, measures=tuple(measures))


def _score_with_rehearsal_marks(*texts: str) -> Score:
    score = score_with_a_short_middle_measure()
    return replace(score, parts=(_part_with_rehearsal_marks(score.parts[0], *texts),))


def test_a_slur_between_two_notes_in_order_is_fine() -> None:
    assert _spanner_issues(start=FIRST_NOTE, end=SECOND_NOTE) == ()


def test_a_slur_that_lost_its_end_is_reported_at_its_start() -> None:
    (issue,) = _spanner_issues(start=FIRST_NOTE, end=SECOND_NOTE, removed_notes=(SECOND_NOTE,))

    assert (issue.target_id, issue.level) == (FIRST_NOTE, IssueLevel.ELEMENT)
    assert "at the end of this slur is gone" in issue.message


def test_a_slur_that_lost_its_start_is_reported_at_its_end() -> None:
    (issue,) = _spanner_issues(start=FIRST_NOTE, end=SECOND_NOTE, removed_notes=(FIRST_NOTE,))

    assert issue.target_id == SECOND_NOTE
    assert "at the start of this slur is gone" in issue.message


def test_a_slur_that_runs_backwards_is_reported() -> None:
    (issue,) = _spanner_issues(start=SECOND_NOTE, end=FIRST_NOTE)

    assert issue.message == "This slur ends before it starts."


def test_a_slur_that_lost_both_ends_is_not_reported() -> None:
    both_notes = (FIRST_NOTE, SECOND_NOTE)

    assert _spanner_issues(start=FIRST_NOTE, end=SECOND_NOTE, removed_notes=both_notes) == ()


def test_rehearsal_marks_counting_upwards_are_fine_even_with_gaps() -> None:
    score = _score_with_rehearsal_marks("A", "c", "AA")

    assert check_rehearsal_order(_context(score)) == ()


def test_a_rehearsal_mark_that_goes_back_is_reported_at_its_measure() -> None:
    score = _score_with_rehearsal_marks("9", "10", "2")

    (issue,) = check_rehearsal_order(_context(score))

    assert issue.target_id == score.parts[0].measures[2].element_id
    assert issue.message == "Rehearsal mark 2 comes after 10, which is out of order."


def test_a_repeated_rehearsal_mark_is_reported() -> None:
    score = _score_with_rehearsal_marks("B", "B")

    assert len(check_rehearsal_order(_context(score))) == 1


def test_a_mark_shared_by_several_parts_is_reported_once() -> None:
    score = score_with_every_field()
    marked_parts = tuple(_part_with_rehearsal_marks(part, "B", "A") for part in score.parts)

    assert len(score.parts) == 2
    assert len(check_rehearsal_order(_context(replace(score, parts=marked_parts)))) == 1


def test_words_as_rehearsal_marks_have_no_order() -> None:
    score = _score_with_rehearsal_marks("B", "Trio", "C")

    assert check_rehearsal_order(_context(score)) == ()


def _score_with_unpaired_end(kind: SpannerEndKind) -> Score:
    score = score_with_a_short_middle_measure()
    unpaired_end = UnpairedSpannerEnd(element_id=element_id_from_text(FIRST_NOTE), kind=kind)
    marked_part = replace(score.parts[0], unpaired_spanner_ends=(unpaired_end,))
    return replace(score, parts=(marked_part,))


@pytest.mark.parametrize(
    ("kind", "message"),
    [
        (SpannerEndKind.SLUR_START, "A slur starts here, but no end was read."),
        (SpannerEndKind.SLUR_END, "A slur ends here, but no start was read."),
        (SpannerEndKind.CRESCENDO_START, "A crescendo starts here, but no end was read."),
        (SpannerEndKind.DIMINUENDO_START, "A diminuendo starts here, but no end was read."),
        (SpannerEndKind.HAIRPIN_END, "A hairpin ends here, but no start was read."),
    ],
)
def test_an_end_read_without_its_partner_is_reported(kind: SpannerEndKind, message: str) -> None:
    (issue,) = check_spanner_ends(_context(_score_with_unpaired_end(kind)))

    assert (issue.target_id, issue.message) == (FIRST_NOTE, message)


def test_a_start_before_a_failed_page_is_not_reported() -> None:
    context = build_check_context(
        score=_score_with_unpaired_end(SpannerEndKind.SLUR_START),
        settings=SETTINGS,
        failed_page_numbers=frozenset({2}),
    )

    assert check_spanner_ends(context) == ()


def test_a_hairpin_on_one_long_note_is_fine() -> None:
    score = score_with_a_short_middle_measure()
    hairpin = Spanner(
        kind=SpannerKind.DIMINUENDO,
        start_element_id=element_id_from_text(FIRST_NOTE),
        end_element_id=element_id_from_text(FIRST_NOTE),
    )
    marked_part = replace(score.parts[0], spanners=(hairpin,))

    assert check_spanner_ends(_context(replace(score, parts=(marked_part,)))) == ()


def _score_with_directions_in_second_measure(*marks: tuple[str, Fraction]) -> Score:
    """A "D" in the first measure, then the given marks at their offsets in the second."""
    score = _score_with_rehearsal_marks("D")
    part = score.parts[0]
    directions = tuple(
        RehearsalMark(place=DirectionPlace(offset=offset), text=text) for text, offset in marks
    )
    second_measure = replace(part.measures[1], directions=directions)
    measures = (part.measures[0], second_measure, *part.measures[2:])
    return replace(score, parts=(replace(part, measures=measures),))


def test_two_marks_at_one_place_get_different_issue_ids() -> None:
    score = _score_with_directions_in_second_measure(("C", Fraction(0)), ("B", Fraction(0)))

    issues = check_rehearsal_order(_context(score))

    assert len({issue.issue_id for issue in issues}) == 2


def test_one_mark_listed_at_two_places_of_a_measure_counts_once() -> None:
    score = _score_with_directions_in_second_measure(("E", Fraction(0)), ("E", Fraction(1, 4)))

    assert check_rehearsal_order(_context(score)) == ()
