"""Decide which judged doubts the app settles and which few stay cases for the user."""

from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict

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
    resolutions: list[Resolution] = []
    for verdict in verdicts:
        issue = verdict.doubt.issue
        if issue is None and (not verdict.edits or verdict.certainty is Certainty.UNSURE):
            continue
        resolutions.append(
            Resolution(
                element_id=verdict.doubt.element_id,
                issue_id=None if issue is None else issue.issue_id,
                edits=verdict.edits,
                certainty=verdict.certainty,
                is_left_to_user=verdict in left_to_user,
            )
        )
    return tuple(resolutions)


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
