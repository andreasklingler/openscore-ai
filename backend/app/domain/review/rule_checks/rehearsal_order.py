"""Check: rehearsal marks count upwards, such as A, B, C or 1, 2, 3.

A mark that does not come after the one before it is most likely misread. Gaps are not
flagged, because a sheet may hold only a part of a piece.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext
from app.domain.score.directions import RehearsalMark
from app.domain.score.measure import Measure
from app.domain.score.score import Part
from app.domain.score.score_position import ScorePosition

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
    reported_places: set[tuple[ScorePosition, str]] = set()
    for part in context.score.parts:
        for mark, previous_text in _marks_out_of_order(part):
            place = (mark.position, mark.text)
            if place in reported_places:
                continue
            reported_places.add(place)
            issues.append(_out_of_order_issue(mark=mark, previous_text=previous_text))
    return tuple(issues)


def _placed_marks(part: Part) -> Iterator[_PlacedMark]:
    """The rehearsal marks of a part in time order, once even when on several staves."""
    seen_places: set[tuple[ScorePosition, str]] = set()
    for measure_index, measure in enumerate(part.measures):
        for direction in sorted(measure.directions, key=lambda item: item.place.offset):
            if not isinstance(direction, RehearsalMark):
                continue
            position = ScorePosition(measure_index=measure_index, offset=direction.place.offset)
            text = direction.text.strip().upper()
            if (position, text) not in seen_places:
                seen_places.add((position, text))
                yield _PlacedMark(measure=measure, position=position, text=text)


def _style_of(text: str) -> _MarkStyle | None:
    """Letters or numbers; `None` for other text, which has no order."""
    if text.isdecimal():
        return _MarkStyle.NUMBERS
    if text.isalpha():
        return _MarkStyle.LETTERS
    return None


def _marks_out_of_order(part: Part) -> Iterator[tuple[_PlacedMark, str]]:
    """Each mark that does not follow the one before it of its style, with that one's text."""
    previous_texts: dict[_MarkStyle, str] = {}
    for mark in _placed_marks(part):
        style = _style_of(mark.text)
        if style is None:
            continue
        previous_text = previous_texts.get(style)
        if previous_text is not None and _rank_of(mark.text) <= _rank_of(previous_text):
            yield mark, previous_text
        previous_texts[style] = mark.text


def _rank_of(text: str) -> _Rank:
    significant_text = text.lstrip("0")
    return _Rank(length=len(significant_text), text=significant_text)


def _out_of_order_issue(*, mark: _PlacedMark, previous_text: str) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=REHEARSAL_ORDER_CHECK_NAME,
        target_id=mark.measure.element_id,
        finding_key=f"rehearsal-{mark.position.offset.numerator}-{mark.position.offset.denominator}",
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=REHEARSAL_ORDER_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=mark.measure.element_id,
        page_number=mark.measure.provenance.page_number,
        position=mark.position,
        message=f"Rehearsal mark {mark.text} comes after {previous_text}, which is out of order.",
        suggested_action=None,
    )
