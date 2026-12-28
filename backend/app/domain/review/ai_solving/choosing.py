"""Decide which judged doubts the app settles and which few stay cases for the user."""

from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict
from app.domain.score.basics.element_id import ElementId, event_id_of_element

_MOST_DOUBTFUL_FIRST = (Certainty.UNSURE, Certainty.LIKELY)


def resolutions_from_verdicts(
    *, verdicts: tuple[Verdict, ...], max_cases: int, other_case_count: int
) -> tuple[Resolution, ...]:
    """Leave the least certain verdicts to the user, up to the limit, and settle the rest.

    A doubt the harmony check alone raised is never a case: its change is applied unless the
    AI is unsure, and otherwise the score stays as read.

    Args:
        verdicts: The AI's answers.
        max_cases: The most cases the user should get.
        other_case_count: Cases the AI did not judge, which count towards the limit.
    """
    left_to_user = _verdicts_left_to_user(
        verdicts=verdicts, case_count=max(max_cases - other_case_count, 0)
    )
    clashing = _clashing_suggestions(verdicts=verdicts, left_to_user=left_to_user)
    return tuple(
        _resolution(verdict=verdict, is_left_to_user=verdict in left_to_user)
        for verdict in verdicts
        if _is_recorded(verdict) and verdict not in clashing
    )


def _clashing_suggestions(
    *, verdicts: tuple[Verdict, ...], left_to_user: list[Verdict]
) -> list[Verdict]:
    """Suggestions left to the user that must not be offered.

    One about a note the app changes by itself was built without that change and would take it
    back. Likewise, only one open case per note may suggest a change: the first one.
    """
    claimed_events = {
        event_id
        for verdict in verdicts
        if verdict not in left_to_user and _is_applied(verdict)
        for event_id in _changed_events(verdict)
    }
    clashing: list[Verdict] = []
    # In the order of the verdicts, not of doubtfulness: the first suggestion about a note wins.
    suggestions = [verdict for verdict in verdicts if verdict in left_to_user]
    for verdict in suggestions:
        events = _changed_events(verdict)
        if events & claimed_events:
            clashing.append(verdict)
        else:
            claimed_events |= events
    return clashing


def _changed_events(verdict: Verdict) -> set[ElementId]:
    return {event_id_of_element(edit.element_id) for edit in verdict.edits}


def _is_recorded(verdict: Verdict) -> bool:
    """A harmony finding that changes nothing leaves no trace."""
    return verdict.doubt.issue is not None or _is_applied(verdict)


def _resolution(*, verdict: Verdict, is_left_to_user: bool) -> Resolution:
    issue = verdict.doubt.issue
    return Resolution(
        element_id=verdict.doubt.element_id,
        issue_id=None if issue is None else issue.issue_id,
        edits=verdict.edits,
        certainty=verdict.certainty,
        is_left_to_user=is_left_to_user,
    )


def resolutions_from_sheet_verdicts(
    *, verdicts: tuple[Verdict, ...], sheet_source_number: int
) -> tuple[Resolution, ...]:
    """Settle what the AI is sure of, and leave every other difference to a part sheet open.

    A difference to a part sheet is changed only when the AI is sure. The review's case limit
    later picks how many of the open ones the user is asked.
    """
    return tuple(
        Resolution(
            element_id=verdict.doubt.element_id,
            issue_id=verdict.doubt.issue.issue_id,
            edits=verdict.edits,
            certainty=verdict.certainty,
            is_left_to_user=verdict.certainty is not Certainty.SURE,
            sheet_source_number=sheet_source_number,
        )
        for verdict in verdicts
        if verdict.doubt.issue is not None
    )


def _is_applied(verdict: Verdict) -> bool:
    """Whether a verdict not left to the user changes the score."""
    is_harmony_guess = verdict.doubt.issue is None and verdict.certainty is Certainty.UNSURE
    return bool(verdict.edits) and not is_harmony_guess


def _verdicts_left_to_user(*, verdicts: tuple[Verdict, ...], case_count: int) -> list[Verdict]:
    doubtful = [
        verdict
        for verdict in verdicts
        if verdict.doubt.issue is not None and verdict.certainty is not Certainty.SURE
    ]
    # Among equally certain verdicts, a change matters more than keeping what was read.
    doubtful.sort(
        key=lambda verdict: (_MOST_DOUBTFUL_FIRST.index(verdict.certainty), not verdict.edits)
    )
    return doubtful[:case_count]
