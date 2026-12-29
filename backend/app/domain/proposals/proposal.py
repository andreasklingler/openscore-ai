"""A change the AI proposes to one bar of one voice, which the user accepts or rejects."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from app.domain.history.bar_changes import BarChange, bar_changes
from app.domain.jobs.job import JobId
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.model.edits import KeepAsRead, ScoreEdit, voice_id_of_edit
from app.domain.score.basics.element_id import VoiceId
from app.domain.score.model.note_texts import note_texts
from app.domain.score.model.score import Score, voices_by_id

_LEAST_SURE_FIRST = (Certainty.UNSURE, Certainty.LIKELY, Certainty.SURE)


class ProposalState(StrEnum):
    """What became of a proposal."""

    OPEN = "open"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    """It is not proposed again."""
    DROPPED = "dropped"
    """The bar changed before the user answered."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Proposal:
    """The edits proposed for one bar of one voice.

    Attributes:
        voice_id: The bar of one voice.
        edits: The changes, in the order to apply them.
        certainty: The lowest certainty the AI had in one of them.
        fingerprint: What the voice said when the AI was asked; see `voice_fingerprint`.
    """

    voice_id: VoiceId
    edits: tuple[ScoreEdit, ...]
    certainty: Certainty
    fingerprint: str


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredProposal:
    """A proposal as it is kept for a job."""

    proposal_id: int
    job_id: JobId
    proposal: Proposal
    state: ProposalState


def voice_fingerprint(*, score: Score, voice_id: VoiceId) -> str:
    """Changes when a note, rest or word of the voice does."""
    voice = voices_by_id(score).get(voice_id)
    texts = () if voice is None else note_texts(voice)
    return hashlib.sha256(repr(texts).encode()).hexdigest()


def is_still_current(*, score: Score, proposal: Proposal) -> bool:
    """Whether the voice still says what it said when the AI was asked."""
    return voice_fingerprint(score=score, voice_id=proposal.voice_id) == proposal.fingerprint


def change_of_proposal(*, score: Score, proposal: Proposal) -> BarChange | None:
    """What the voice says before and after; None if no note, rest or word would differ.

    The proposal has to be current for `score`.
    """
    changed_score = score
    for edit in proposal.edits:
        changed_score = apply_score_edit(score=changed_score, edit=edit)
    for change in bar_changes(before=score, after=changed_score):
        if change.place.voice_id == proposal.voice_id:
            return change
    return None


def proposals_from_resolutions(
    *, score: Score, resolutions: tuple[Resolution, ...]
) -> tuple[Proposal, ...]:
    """One proposal for every voice the AI would change."""
    edits_by_voice: defaultdict[VoiceId, list[ScoreEdit]] = defaultdict(list)
    certainties: defaultdict[VoiceId, list[Certainty]] = defaultdict(list)
    for resolution in resolutions:
        for edit in resolution.edits:
            voice_id = voice_id_of_edit(edit)
            if voice_id is None or isinstance(edit, KeepAsRead):
                continue
            edits_by_voice[voice_id].append(edit)
            certainties[voice_id].append(resolution.certainty)
    proposals = (
        Proposal(
            voice_id=voice_id,
            edits=tuple(edits),
            certainty=min(certainties[voice_id], key=_LEAST_SURE_FIRST.index),
            fingerprint=voice_fingerprint(score=score, voice_id=voice_id),
        )
        for voice_id, edits in edits_by_voice.items()
    )
    return tuple(
        proposal
        for proposal in proposals
        if change_of_proposal(score=score, proposal=proposal) is not None
    )
