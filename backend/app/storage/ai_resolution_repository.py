"""Save and load what the AI settled of a job's review, as JSON read back through Pydantic."""

from typing import Literal

from sqlalchemy.orm import Session

from app.domain.jobs.job import JobId
from app.domain.review.ai_solving.resolutions import AiCall, Certainty, Resolution
from app.domain.review.issue_id import IssueId
from app.domain.score.element_id import element_id_from_text
from app.storage.stored_score import StoredModel
from app.storage.stored_score_edit import (
    StoredScoreEdit,
    score_edit_from_stored_score_edit,
    stored_score_edit_from_score_edit,
)
from app.storage.tables import JobAiResolutionsRow


class StoredResolution(StoredModel):
    """A stored `Resolution`."""

    element_id: str
    issue_id: str | None
    edits: tuple[StoredScoreEdit, ...]
    certainty: Literal["sure", "likely", "unsure"]
    is_left_to_user: bool


class StoredCall(StoredModel):
    """Where one answer came from."""

    provider: str
    model: str
    prompt_version: str
    answered_at: str
    input_tokens: int
    output_tokens: int


class StoredResolutions(StoredModel):
    """The resolutions of one job."""

    resolutions: tuple[StoredResolution, ...]
    calls: tuple[StoredCall, ...] = ()


class AiResolutionRepository:
    """Saves and loads a job's resolutions. Flushes, but never commits: the caller does."""

    def __init__(self, *, session: Session) -> None:
        """Use `session` for every query."""
        self._session = session

    def save_resolutions(
        self,
        *,
        job_id: JobId,
        resolutions: tuple[Resolution, ...],
        calls: tuple[AiCall, ...] = (),
    ) -> None:
        """Save the job's resolutions, in place of earlier ones."""
        stored = StoredResolutions(
            resolutions=tuple(_stored_resolution(resolution) for resolution in resolutions),
            calls=tuple(_stored_call(call) for call in calls),
        )
        row = JobAiResolutionsRow(job_id=job_id, resolutions_json=stored.model_dump_json())
        self._session.merge(row)
        self._session.flush()

    def list_resolutions(self, job_id: JobId) -> tuple[Resolution, ...]:
        """Return the job's resolutions; none if the AI did not solve its review.

        Raises:
            pydantic.ValidationError: If the stored JSON does not match `StoredResolutions`.
        """
        row = self._session.get(JobAiResolutionsRow, job_id)
        if row is None:
            return ()
        stored = StoredResolutions.model_validate_json(row.resolutions_json)
        return tuple(_resolution(stored_resolution) for stored_resolution in stored.resolutions)


def _stored_resolution(resolution: Resolution) -> StoredResolution:
    return StoredResolution(
        element_id=resolution.element_id,
        issue_id=resolution.issue_id,
        edits=tuple(stored_score_edit_from_score_edit(edit) for edit in resolution.edits),
        certainty=resolution.certainty.value,
        is_left_to_user=resolution.is_left_to_user,
    )


def _stored_call(call: AiCall) -> StoredCall:
    return StoredCall(
        provider=call.provider,
        model=call.model,
        prompt_version=call.prompt_version,
        answered_at=call.answered_at.isoformat(),
        input_tokens=call.input_tokens,
        output_tokens=call.output_tokens,
    )


def _resolution(stored: StoredResolution) -> Resolution:
    return Resolution(
        element_id=element_id_from_text(stored.element_id),
        issue_id=None if stored.issue_id is None else IssueId(stored.issue_id),
        edits=tuple(score_edit_from_stored_score_edit(edit) for edit in stored.edits),
        certainty=Certainty(stored.certainty),
        is_left_to_user=stored.is_left_to_user,
    )
