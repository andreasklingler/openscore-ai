"""Every correction the app makes on a stored score, in one place.

The stored score keeps what was read. Review, rendering and export all call this function, so
they see the same corrected score, and a correction the user undid is left out everywhere.
"""

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic.page_key_slip import correct_page_key_slips
from app.domain.review.corrections.automatic.pre_correction import unconfirmed_corrected_element_ids
from app.domain.review.model.edits.sign_edit_types import MarkBesideNotes
from app.domain.review.model.records.corrected_score import AutomaticCorrections
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    accepted_issue_ids,
    decided_issue_ids,
    voices_corrected_by_user,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score


def apply_automatic_corrections(
    *,
    score: Score,
    decisions: tuple[RecordedDecision, ...],
    resolutions: tuple[Resolution, ...] = (),
) -> AutomaticCorrections:
    """Correct what cannot be right in a stored score version, then make the AI's changes.

    Args:
        score: The stored version. It is not modified.
        decisions: The user's decisions; what they undid or changed themselves stays.
        resolutions: What the AI settled when the sheet was read.
    """
    user_changes = _user_changes(decisions)
    key_corrections = correct_page_key_slips(score=score, decisions=decisions)
    ai_corrections = apply_ai_resolutions(
        score=key_corrections.score, resolutions=resolutions, user_changes=user_changes
    )
    return AutomaticCorrections(
        score=ai_corrections.score,
        issues=(*key_corrections.issues, *ai_corrections.issues),
        handled_issue_ids=ai_corrections.handled_issue_ids,
        changed_event_ids=ai_corrections.changed_event_ids,
        applied_ai_changes=ai_corrections.applied_ai_changes,
        measured_element_ids_by_issue=ai_corrections.measured_element_ids_by_issue,
    )


def marked_element_ids(
    *, score: Score, decisions: tuple[RecordedDecision, ...], corrections: AutomaticCorrections
) -> frozenset[ElementId]:
    """The notes and rests changed automatically that the user has not decided on yet.

    Args:
        score: The stored version.
        decisions: The user's decisions.
        corrections: What `apply_automatic_corrections` made of the score.
    """
    decided = decided_issue_ids(decisions)
    measured_ids = {
        element_id
        for issue_id, element_ids in corrections.measured_element_ids_by_issue.items()
        if issue_id not in decided
        for element_id in element_ids
    }
    return unconfirmed_corrected_element_ids(score=score, decisions=decisions) | measured_ids


def _user_changes(decisions: tuple[RecordedDecision, ...]) -> UserChanges:
    return UserChanges(
        undone_issue_ids=accepted_issue_ids(decisions),
        edited_element_ids=_elements_edited_by_user(decisions),
        locked_voice_ids=voices_corrected_by_user(decisions),
    )


def _elements_edited_by_user(decisions: tuple[RecordedDecision, ...]) -> frozenset[ElementId]:
    """The notes and rests an edit of the user says something about; a dynamic or slur says nothing.

    An undone correction counts too: the user said what the note is.
    """
    element_ids: set[ElementId] = set()
    for decision in decisions:
        for edit in decision.accepted_edits:
            is_about_the_note = not isinstance(edit, MarkBesideNotes)
            if is_about_the_note:
                element_ids.add(edit.element_id)
    return frozenset(element_ids)
