"""The rule checks for slurs, hairpins and rehearsal marks."""

from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, build_check_context
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.review.rule_checks.structure.rehearsal_order import check_rehearsal_order
from app.domain.review.rule_checks.structure.spanner_ends import check_spanner_ends
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.directions import DirectionPlace, RehearsalMark
from app.domain.score.marks.spanners import Spanner, SpannerEndKind, SpannerKind, UnpairedSpannerEnd
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.score import Part, Score
from tests.support.sample_scores import score_with_a_short_middle_measure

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


def test_a_slur_that_runs_backwards_is_reported() -> None:
    (issue,) = _spanner_issues(start=SECOND_NOTE, end=FIRST_NOTE)

    assert issue.message == "This slur ends before it starts."


def test_a_rehearsal_mark_that_goes_back_is_reported_at_its_measure() -> None:
    score = _score_with_rehearsal_marks("9", "10", "2")

    (issue,) = check_rehearsal_order(_context(score))

    assert issue.target_id == score.parts[0].measures[2].element_id
    assert issue.message == "Rehearsal mark 2 comes after 10, which is out of order."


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


def test_a_start_that_an_added_slur_joins_is_not_reported() -> None:
    score = _score_with_unpaired_end(SpannerEndKind.SLUR_START)
    slur = Spanner(
        kind=SpannerKind.SLUR,
        start_element_id=element_id_from_text(FIRST_NOTE),
        end_element_id=element_id_from_text(SECOND_NOTE),
    )
    joined_part = replace(score.parts[0], spanners=(slur,))

    assert check_spanner_ends(_context(replace(score, parts=(joined_part,)))) == ()
