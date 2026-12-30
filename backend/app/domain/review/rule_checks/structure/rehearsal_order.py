"""Check: rehearsal marks count upwards, such as A, B, C or 1, 2, 3.

A mark that does not come after the one before it is most likely misread. Gaps are not
flagged, because a sheet may hold only a part of a piece.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from itertools import chain

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.score.basics.score_position import ScorePosition
from app.domain.score.marks.directions import RehearsalMark
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part

REHEARSAL_ORDER_CHECK_NAME = "rehearsal_order"


class _MarkStyle(StrEnum):
    """Letters and numbers are counted apart."""

    LETTERS = "letters"
    NUMBERS = "numbers"


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class _Rank:
    """The place of a mark in its sequence: Z comes before AA, 9 before 10."""

    length: int
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlacedMark:
    measure: Measure
    position: ScorePosition
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _MarkOutOfOrder:
    mark: _PlacedMark
    previous_text: str


def check_rehearsal_order(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find rehearsal marks that do not come after the mark before them.

    Each part is checked on its own. Parts often repeat the same marks, so a mark that is
    wrong in several parts is reported only for the first. No fix is suggested.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per mark out of order.
    """
    issues: list[ReviewIssue] = []
    reported_marks: set[tuple[int, str]] = set()
    for out_of_order in chain.from_iterable(map(_marks_out_of_order, context.score.parts)):
        key = (out_of_order.mark.position.measure_index, out_of_order.mark.text)
        is_reported = key in reported_marks
        if not is_reported:
            reported_marks.add(key)
            issues.append(_out_of_order_issue(out_of_order))
    return tuple(issues)


def _placed_marks(part: Part) -> Iterator[_PlacedMark]:
    """The rehearsal marks of a part in time order, once per measure even on several staves."""
    seen_marks: set[tuple[int, str]] = set()
    for mark in _all_marks(part):
        key = (mark.position.measure_index, mark.text)
        is_seen = key in seen_marks
        if not is_seen:
            seen_marks.add(key)
            yield mark


def _all_marks(part: Part) -> Iterator[_PlacedMark]:
    for measure_index, measure in enumerate(part.measures):
        for direction in _rehearsal_marks(measure):
            position = ScorePosition(measure_index=measure_index, offset=direction.place.offset)
            text = direction.text.strip().upper()
            yield _PlacedMark(measure=measure, position=position, text=text)


def _rehearsal_marks(measure: Measure) -> list[RehearsalMark]:
    marks = [mark for mark in measure.directions if isinstance(mark, RehearsalMark)]
    return sorted(marks, key=lambda mark: mark.place.offset)


def _style_of(text: str) -> _MarkStyle | None:
    """Letters (A, B, AA) or numbers; `None` for other text, which has no order."""
    if text.isdecimal():
        return _MarkStyle.NUMBERS
    if text.isalpha() and len(set(text)) == 1:
        return _MarkStyle.LETTERS
    return None


def _marks_out_of_order(part: Part) -> Iterator[_MarkOutOfOrder]:
    """A mark is out of order if it does not come after the one before it of its style."""
    previous_texts: dict[_MarkStyle, str] = {}
    for style, mark in _marks_with_an_order(part):
        previous_text = previous_texts.get(style)
        if previous_text is not None and _rank_of(mark.text) <= _rank_of(previous_text):
            yield _MarkOutOfOrder(mark=mark, previous_text=previous_text)
        previous_texts[style] = mark.text


def _marks_with_an_order(part: Part) -> Iterator[tuple[_MarkStyle, _PlacedMark]]:
    """Letters and numbers have an order; other texts do not."""
    for mark in _placed_marks(part):
        style = _style_of(mark.text)
        if style is not None:
            yield style, mark


def _rank_of(text: str) -> _Rank:
    significant_text = text.lstrip("0")
    return _Rank(length=len(significant_text), text=significant_text)


def _out_of_order_issue(out_of_order: _MarkOutOfOrder) -> ReviewIssue:
    mark = out_of_order.mark
    issue_id = issue_id_for_element(
        check_name=REHEARSAL_ORDER_CHECK_NAME,
        target_id=mark.measure.element_id,
        finding_key=f"rehearsal-{mark.text}",
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=REHEARSAL_ORDER_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=mark.measure.element_id,
        page_number=mark.measure.provenance.page_number,
        position=mark.position,
        message=(
            f"Rehearsal mark {mark.text} comes after {out_of_order.previous_text}, "
            "which is out of order."
        ),
        suggested_action=None,
    )
