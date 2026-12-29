"""List, accept and reject what the checks of a job proposed."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.history.bar_changes import BarChange
from app.domain.jobs.job import JobId, JobStateConflictError
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.proposals.proposal import (
    ProposalState,
    StoredProposal,
    change_of_proposal,
    is_still_current,
)
from app.domain.review.corrections.automatic_corrections import apply_automatic_corrections
from app.domain.review.corrections.user_correction import SubmittedEdits, accept_edits
from app.domain.score.model.score import Score
from app.services.review.note_corrections import save_correction, stored_review, take_write_lock
from app.storage.repositories.proposal_repository import ProposalRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenProposal:
    """A proposal that still fits the score, with what it would change."""

    stored: StoredProposal
    change: BarChange


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalList:
    """The proposals to show: the open ones, and those dropped because the bar changed."""

    open_proposals: tuple[OpenProposal, ...]
    dropped_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalAnswer:
    """The proposals the user answers."""

    job_id: JobId
    proposal_ids: frozenset[int]


class ProposalService:
    """What the user does with proposals."""

    def __init__(self, *, session_factory: sessionmaker[Session]) -> None:
        """Use `session_factory` for the database."""
        self._session_factory = session_factory

    def list_proposals(self, job_id: JobId) -> ProposalList:
        """The open proposals; one whose bar changed meanwhile is dropped from now on.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            score = _shown_score(session=session, job_id=job_id)
            repository = ProposalRepository(session=session)
            open_proposals: list[OpenProposal] = []
            for stored in _open_proposals(repository=repository, job_id=job_id):
                change = _change_if_current(score=score, stored=stored)
                if change is None:
                    repository.set_state(
                        proposal_id=stored.proposal_id, state=ProposalState.DROPPED
                    )
                else:
                    open_proposals.append(OpenProposal(stored=stored, change=change))
            dropped_count = sum(
                stored.state is ProposalState.DROPPED
                for stored in repository.list_proposals(job_id)
            )
            session.commit()
        return ProposalList(open_proposals=tuple(open_proposals), dropped_count=dropped_count)

    def accept(self, answer: ProposalAnswer) -> None:
        """Save the score once for every proposal that still fits, as the user's correction.

        Raises:
            JobNotFoundError: If there is no job with the answer's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        job_id = answer.job_id
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            repository = ProposalRepository(session=session)
            for stored in _open_proposals(repository=repository, job_id=job_id):
                if stored.proposal_id in answer.proposal_ids:
                    state = _accept_one(session=session, stored=stored)
                    repository.set_state(proposal_id=stored.proposal_id, state=state)
            session.commit()

    def reject(self, answer: ProposalAnswer) -> None:
        """Keep the score; the same change is not proposed again.

        Raises:
            JobNotFoundError: If there is no job with the answer's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        job_id = answer.job_id
        with self._session_factory() as session:
            take_write_lock(session=session, job_id=job_id)
            repository = ProposalRepository(session=session)
            for stored in _open_proposals(repository=repository, job_id=job_id):
                if stored.proposal_id in answer.proposal_ids:
                    repository.set_state(
                        proposal_id=stored.proposal_id, state=ProposalState.REJECTED
                    )
            session.commit()


def _open_proposals(*, repository: ProposalRepository, job_id: JobId) -> list[StoredProposal]:
    proposals = repository.list_proposals(job_id)
    return [stored for stored in proposals if stored.state is ProposalState.OPEN]


def _current_version(*, session: Session, job_id: JobId) -> ScoreVersion:
    version = ScoreVersionRepository(session=session).get_current_version_number(job_id)
    if version is None:
        message = "The piece has no score yet."
        raise JobStateConflictError(message=message)
    return version


def _shown_score(*, session: Session, job_id: JobId) -> Score:
    version = _current_version(session=session, job_id=job_id)
    review = stored_review(session=session, job_id=job_id, version=version)
    shown = apply_automatic_corrections(
        score=review.saved_score, decisions=review.decisions, resolutions=review.resolutions
    )
    return shown.score


def _change_if_current(*, score: Score, stored: StoredProposal) -> BarChange | None:
    if not is_still_current(score=score, proposal=stored.proposal):
        return None
    return change_of_proposal(score=score, proposal=stored.proposal)


def _accept_one(*, session: Session, stored: StoredProposal) -> ProposalState:
    """Save the proposal on the current version, unless its bar changed."""
    job_id = stored.job_id
    version = _current_version(session=session, job_id=job_id)
    shown = _shown_score(session=session, job_id=job_id)
    if not is_still_current(score=shown, proposal=stored.proposal):
        return ProposalState.DROPPED
    corrected = accept_edits(
        review=stored_review(session=session, job_id=job_id, version=version),
        submitted=SubmittedEdits(
            job_id=job_id, edits=stored.proposal.edits, seen_score_version=version
        ),
    )
    save_correction(session=session, corrected=corrected)
    return ProposalState.ACCEPTED
