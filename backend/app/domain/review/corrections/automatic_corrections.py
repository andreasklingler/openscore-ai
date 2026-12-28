"""Every correction the app makes on a stored score, in one place.

The stored score keeps what was read. Review, rendering and export all call this function, so
they see the same corrected score, and a correction the user undid is left out everywhere.
"""

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.page_key_slip import correct_page_key_slips
from app.domain.review.corrections.user_correction import USER_CORRECTION_CHECK_NAME
from app.domain.review.model.corrected_score import AutomaticCorrections
from app.domain.review.model.issue_id import is_issue_of_check
from app.domain.review.model.recorded_decisions import RecordedDecision, accepted_issue_ids
from app.domain.score.basics.element_id import voice_id_of_element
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
    )


def _user_changes(decisions: tuple[RecordedDecision, ...]) -> UserChanges:
    return UserChanges(
        undone_issue_ids=accepted_issue_ids(decisions),
        # An undone correction counts too: the user said what the note is.
        edited_element_ids=frozenset(
            edit.element_id for decision in decisions for edit in decision.accepted_edits
        ),
        locked_voice_ids=_voices_corrected_by_user(decisions),
    )


def _voices_corrected_by_user(decisions: tuple[RecordedDecision, ...]) -> frozenset[str]:
    """A note the user corrected themselves locks its bar of its voice."""
    voice_ids: set[str] = set()
    for decision in decisions:
        if is_issue_of_check(issue_id=decision.issue_id, check_name=USER_CORRECTION_CHECK_NAME):
            voice_ids.update(
                voice_id_of_element(edit.element_id) for edit in decision.accepted_edits
            )
    return frozenset(voice_ids)
