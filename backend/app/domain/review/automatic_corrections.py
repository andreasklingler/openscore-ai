"""Every correction the app makes on a stored score, in one place.

The stored score keeps what was read. Review, rendering and export all call this function, so
they see the same corrected score, and a correction the user undid is left out everywhere.
"""

from app.domain.review.corrected_score import AutomaticCorrections
from app.domain.review.page_key_slip import correct_page_key_slips
from app.domain.review.recorded_decisions import RecordedDecision
from app.domain.score.score import Score


def apply_automatic_corrections(
    *, score: Score, decisions: tuple[RecordedDecision, ...]
) -> AutomaticCorrections:
    """Correct what cannot be right in a stored score version.

    Args:
        score: The stored version. It is not modified.
        decisions: The job's decisions; an accepted correction issue undoes the correction.
    """
    return correct_page_key_slips(score=score, decisions=decisions)
