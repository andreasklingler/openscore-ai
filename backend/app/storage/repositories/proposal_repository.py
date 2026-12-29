"""Stores the proposals of a job's checks."""

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.domain.jobs.job import JobId
from app.domain.proposals.proposal import Proposal, ProposalState, StoredProposal
from app.domain.review.ai_solving.resolutions import Certainty
from app.domain.score.basics.element_id import VoiceId
from app.storage.engine.tables import ScoreProposalRow
from app.storage.formats.stored_score_edit import (
    edits_from_stored_accepted_edits,
    stored_accepted_edits_from_edits,
    stored_accepted_edits_from_json,
)


class ProposalRepository:
    """Reads and writes the `score_proposals` rows. Flushes, never commits."""

    def __init__(self, *, session: Session) -> None:
        """Work in the transaction of `session`."""
        self._session = session

    def add_open(self, *, job_id: JobId, proposals: tuple[Proposal, ...]) -> None:
        """Add open proposals, in place of the open ones for the same voices."""
        voice_ids = [proposal.voice_id for proposal in proposals]
        self._session.execute(
            delete(ScoreProposalRow).where(
                ScoreProposalRow.job_id == job_id,
                ScoreProposalRow.voice_id.in_(voice_ids),
                ScoreProposalRow.state == ProposalState.OPEN,
            )
        )
        for proposal in proposals:
            edits = stored_accepted_edits_from_edits(proposal.edits)
            self._session.add(
                ScoreProposalRow(
                    job_id=job_id,
                    voice_id=proposal.voice_id,
                    edits_json=edits.model_dump_json(),
                    certainty=proposal.certainty.value,
                    fingerprint=proposal.fingerprint,
                    state=ProposalState.OPEN.value,
                )
            )
        self._session.flush()

    def list_proposals(self, job_id: JobId) -> tuple[StoredProposal, ...]:
        """Return the job's proposals in the order they were made."""
        statement = (
            select(ScoreProposalRow)
            .where(ScoreProposalRow.job_id == job_id)
            .order_by(ScoreProposalRow.id)
        )
        return tuple(map(_stored_proposal, self._session.scalars(statement)))

    def set_state(self, *, proposal_id: int, state: ProposalState) -> None:
        """Move an open proposal to `state`."""
        self._session.execute(
            update(ScoreProposalRow)
            .where(
                ScoreProposalRow.id == proposal_id,
                ScoreProposalRow.state == ProposalState.OPEN,
            )
            .values(state=state.value)
        )


def _stored_proposal(row: ScoreProposalRow) -> StoredProposal:
    stored_edits = stored_accepted_edits_from_json(row.edits_json)
    return StoredProposal(
        proposal_id=row.id,
        job_id=JobId(row.job_id),
        proposal=Proposal(
            voice_id=VoiceId(row.voice_id),
            edits=edits_from_stored_accepted_edits(stored_edits),
            certainty=Certainty(row.certainty),
            fingerprint=row.fingerprint,
        ),
        state=ProposalState(row.state),
    )
