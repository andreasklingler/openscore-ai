"""Decide which judged doubts the app settles and which few stay cases for the user."""

from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict
from app.domain.score.element_id import event_id_of_element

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
    changed_events = {
        event_id_of_element(edit.element_id)
        for verdict in verdicts
        if verdict not in left_to_user and _is_applied(verdict)
        for edit in verdict.edits
    }
    resolutions: list[Resolution] = []
    for verdict in verdicts:
        issue = verdict.doubt.issue
        if issue is None and not _is_applied(verdict):
            continue
        is_left_to_user = verdict in left_to_user
        if is_left_to_user:
            events = {event_id_of_element(edit.element_id) for edit in verdict.edits}
            if events & changed_events:
                # Its suggestion was built without that change and would take it back.
                continue
            # Likewise, only one open case per note may suggest a change.
            changed_events |= events
        resolutions.append(
            Resolution(
                element_id=verdict.doubt.element_id,
                issue_id=None if issue is None else issue.issue_id,
                edits=verdict.edits,
                certainty=verdict.certainty,
                is_left_to_user=is_left_to_user,
            )
        )
    return tuple(resolutions)


def resolutions_from_sheet_verdicts(
    *, verdicts: tuple[Verdict, ...], sheet_source_number: int
) -> tuple[Resolution, ...]:
    """Settle what the AI is sure of, and leave every other difference to a part sheet open.

    A difference to a part sheet is changed only when the AI is sure. The review's case limit
    later picks how many of the open ones the user is asked. A note asked about again after a
    change, without a difference of its own, is changed only when the AI is sure, too.
    """
    return tuple(
        Resolution(
            element_id=verdict.doubt.element_id,
            issue_id=None if verdict.doubt.issue is None else verdict.doubt.issue.issue_id,
            edits=verdict.edits,
            certainty=verdict.certainty,
            is_left_to_user=verdict.certainty is not Certainty.SURE,
            sheet_source_number=sheet_source_number,
        )
        for verdict in verdicts
        if verdict.doubt.issue is not None
        or (verdict.certainty is Certainty.SURE and verdict.edits)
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
