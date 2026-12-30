"""What every part of an undo works with."""

from dataclasses import dataclass
from http import HTTPStatus

from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError


class NothingToUndoError(OpenScoreError):
    """There is no correction of the user that can be taken back."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoresAroundCorrection:
    """The saved versions an undo works with."""

    current: Score
    before: Score
    """The version the user corrected."""
    after: Score
    """The version the correction made."""
