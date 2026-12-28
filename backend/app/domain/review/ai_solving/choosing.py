"""Decide which judged doubts the app settles and which few stay cases for the user."""

from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict
from app.domain.score.basics.element_id import ElementId, event_id_of_element

_MOST_DOUBTFUL_FIRST = (Certainty.UNSURE, Certainty.LIKELY)


def resolutions_from_verdicts(
    *, verdicts: tuple[Verdict, ...], max_cases: int, other_case_count: int
) -> tuple[Resolution, ...]:
    """The user decides the least certain verdicts, up to the limit; the app settles the rest.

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
    settled_by_app = [verdict for verdict in verdicts if verdict not in left_to_user]
    offered = _suggestions_to_offer(
        suggestions=[verdict for verdict in verdicts if verdict in left_to_user],
        notes_changed_by_app=_notes_changed_by_app(settled_by_app),
    )
    resolutions: list[Resolution] = []
    for verdict in verdicts:
        is_offered = verdict in offered
        is_settled = verdict in settled_by_app and _is_recorded(verdict)
        if is_offered or is_settled:
            resolutions.append(_resolution(verdict=verdict, is_left_to_user=is_offered))
    return tuple(resolutions)


def _suggestions_to_offer(
    *, suggestions: list[Verdict], notes_changed_by_app: set[ElementId]
) -> list[Verdict]:
    """A note gets at most one suggestion, and only if the app leaves it unchanged.

    A suggestion about a note the app changes was built without that change and would take it
    back. Of two suggestions about one note, the first in the score's order is offered.
    """
    taken_notes = set(notes_changed_by_app)
    offered: list[Verdict] = []
    for suggestion in suggestions:
        notes = _notes_changed_by(suggestion)
        is_every_note_free = taken_notes.isdisjoint(notes)
        if is_every_note_free:
            offered.append(suggestion)
            taken_notes |= notes
    return offered


def _notes_changed_by_app(settled_by_app: list[Verdict]) -> set[ElementId]:
    notes: set[ElementId] = set()
    for verdict in settled_by_app:
        if _is_applied(verdict):
            notes |= _notes_changed_by(verdict)
    return notes


def _notes_changed_by(verdict: Verdict) -> set[ElementId]:
    """The notes and chords a verdict would change."""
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
            is_left_to_user=verdict.certainty in _MOST_DOUBTFUL_FIRST,
            sheet_source_number=sheet_source_number,
        )
        for verdict in verdicts
        if verdict.doubt.issue is not None
    )


def _is_applied(verdict: Verdict) -> bool:
    """A verdict the app settles changes the score, unless it is only an unsure harmony guess."""
    is_harmony_guess = verdict.doubt.issue is None and verdict.certainty is Certainty.UNSURE
    if is_harmony_guess:
        return False
    return bool(verdict.edits)


def _verdicts_left_to_user(*, verdicts: tuple[Verdict, ...], case_count: int) -> list[Verdict]:
    """The least certain verdicts about review issues are the user's cases."""
    doubtful: list[Verdict] = []
    for verdict in verdicts:
        has_issue = verdict.doubt.issue is not None
        is_doubtful = verdict.certainty in _MOST_DOUBTFUL_FIRST
        if has_issue and is_doubtful:
            doubtful.append(verdict)
    # Among equally certain verdicts, a change matters more than keeping what was read.
    doubtful.sort(
        key=lambda verdict: (_MOST_DOUBTFUL_FIRST.index(verdict.certainty), not verdict.edits)
    )
    return doubtful[:case_count]
