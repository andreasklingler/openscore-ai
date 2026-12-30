"""A change the AI proposes to one bar of one voice, which the user accepts or rejects."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from app.domain.history.bar_changes import BarChange, bar_changes
from app.domain.jobs.job import JobId
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.model.edits.score_edit import ScoreEdit, voice_id_of_edit
from app.domain.score.basics.element_id import VoiceId
from app.domain.score.model.events import notes_and_rests_of_event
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
    """Changes when a note, rest or word of the voice does, or a note is replaced by another."""
    voice = voices_by_id(score).get(voice_id)
    if voice is None:
        return hashlib.sha256(b"").hexdigest()
    element_ids = [
        element.element_id for event in voice.events for element in notes_and_rests_of_event(event)
    ]
    said = repr((element_ids, note_texts(voice)))
    return hashlib.sha256(said.encode()).hexdigest()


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
    """One proposal for every voice in which the AI would change a note, rest or word."""
    proposals: list[Proposal] = []
    for voice_id, voice_resolutions in _resolutions_by_voice(resolutions).items():
        certainties = [resolution.certainty for resolution in voice_resolutions]
        proposal = Proposal(
            voice_id=voice_id,
            edits=_edits_in_voice(resolutions=voice_resolutions, voice_id=voice_id),
            certainty=min(certainties, key=_LEAST_SURE_FIRST.index),
            fingerprint=voice_fingerprint(score=score, voice_id=voice_id),
        )
        if change_of_proposal(score=score, proposal=proposal) is not None:
            proposals.append(proposal)
    return tuple(proposals)


def _edits_in_voice(*, resolutions: list[Resolution], voice_id: VoiceId) -> tuple[ScoreEdit, ...]:
    edits: list[ScoreEdit] = []
    for resolution in resolutions:
        edits.extend(edit for edit in resolution.edits if voice_id_of_edit(edit) == voice_id)
    return tuple(edits)


def proposals_to_save(
    *, proposals: tuple[Proposal, ...], rejected: tuple[Proposal, ...]
) -> tuple[Proposal, ...]:
    """What the user rejected is not proposed again."""
    rejected_edits = [proposal.edits for proposal in rejected]
    return tuple(proposal for proposal in proposals if proposal.edits not in rejected_edits)


def _resolutions_by_voice(
    resolutions: tuple[Resolution, ...],
) -> dict[VoiceId, list[Resolution]]:
    """The resolutions that change something, under each voice they change."""
    by_voice: defaultdict[VoiceId, list[Resolution]] = defaultdict(list)
    for resolution in resolutions:
        for voice_id in _changed_voice_ids(resolution):
            by_voice[voice_id].append(resolution)
    return dict(by_voice)


def _changed_voice_ids(resolution: Resolution) -> list[VoiceId]:
    """The voices whose notes the resolution's edits change, each once."""
    voice_ids: dict[VoiceId, None] = {}
    for edit in resolution.edits:
        voice_id = voice_id_of_edit(edit)
        if voice_id is not None:
            voice_ids[voice_id] = None
    return list(voice_ids)
