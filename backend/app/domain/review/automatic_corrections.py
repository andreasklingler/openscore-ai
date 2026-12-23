"""Every correction the app makes on a stored score, in one place.

The stored score keeps what was read. Review, rendering and export all call this function, so
they see the same corrected score, and a correction the user undid is left out everywhere.
"""

from app.domain.review.corrected_score import AutomaticCorrections
from app.domain.review.issue_id import IssueId
from app.domain.review.page_key_slip import correct_page_key_slips
from app.domain.score.score import Score


def apply_automatic_corrections(
    *, score: Score, undone_issue_ids: frozenset[IssueId]
) -> AutomaticCorrections:
    """Correct what cannot be right in a stored score version.

    Args:
        score: The stored version. It is not modified.
        undone_issue_ids: The corrections the user has undone, which are left out.
    """
    return correct_page_key_slips(score=score, undone_issue_ids=undone_issue_ids)
