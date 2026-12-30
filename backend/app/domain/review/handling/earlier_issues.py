"""Which issues of an earlier check can still be shown after the score changed."""

from collections.abc import Iterator

from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score


def issues_that_still_hold(
    *, issues: tuple[ReviewIssue, ...], checked_score: Score, current_score: Score
) -> tuple[ReviewIssue, ...]:
    """An earlier issue is shown only if the bar it points into is as it was checked.

    Issues about a page, a part or the whole score point into no bar and stay.

    Args:
        issues: The issues found on `checked_score`.
        checked_score: The score the earlier check read.
        current_score: The score now.

    Returns:
        The issues that can be shown until the new check is done, in their order.
    """
    changed_ids = _ids_in_changed_bars(checked_score=checked_score, current_score=current_score)
    return tuple(issue for issue in issues if issue.target_id not in changed_ids)


def _ids_in_changed_bars(*, checked_score: Score, current_score: Score) -> frozenset[str]:
    current_bars = {bar.element_id: bar for bar in _bars(current_score)}
    changed_ids: set[str] = set()
    for checked_bar in _bars(checked_score):
        is_changed = current_bars.get(checked_bar.element_id) != checked_bar
        if is_changed:
            changed_ids.update(_ids_in_bar(checked_bar))
    return frozenset(changed_ids)


def _bars(score: Score) -> Iterator[Measure]:
    for part in score.parts:
        yield from part.measures


def _ids_in_bar(bar: Measure) -> Iterator[str]:
    yield bar.element_id
    for voice in bar.voices:
        for event in voice.events:
            for note_or_rest in notes_and_rests_of_event(event):
                yield note_or_rest.element_id
