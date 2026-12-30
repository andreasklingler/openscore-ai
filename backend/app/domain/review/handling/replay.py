"""Replaying accepted fixes on a score assembled again after a page retry.

Each accepted decision stores the exact edits that were applied, so the replay applies what the
user accepted instead of working the fix out again. Element ids are stable, so fixes on pages
that were not read again apply unchanged (see "Retrying a page" in docs/spec/modules/review.md).
"""

from dataclasses import dataclass

from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionReplay:
    """The result of replaying the accepted decisions on a score.

    Attributes:
        score: The score with every accepted fix that still fits applied, in decision order.
        stale_decisions: The accepted decisions whose edits no longer fit, in decision order.
            The caller deletes them, so their issues show up again if a check still finds them.
    """

    score: Score
    stale_decisions: tuple[RecordedDecision, ...]


def replay_accepted_decisions(
    *, score: Score, decisions: tuple[RecordedDecision, ...]
) -> DecisionReplay:
    """Apply the edits of every accepted decision to `score`, in the order they were made.

    Keep decisions change nothing and are skipped. A decision's edits are applied together:
    if one of them no longer fits, none of them is applied and the decision is stale.

    Args:
        score: The score assembled again from the pages. It is not modified.
        decisions: The job's decisions in the order they were made.

    Returns:
        The replayed score and the stale decisions.
    """
    replayed_score = score
    stale_decisions: list[RecordedDecision] = []
    for decision in decisions:
        if decision.kind is not DecisionKind.ACCEPT:
            continue
        try:
            replayed_score = _score_with_edits_applied(
                score=replayed_score, edits=decision.accepted_edits
            )
        except StaleEditError:
            stale_decisions.append(decision)
    return DecisionReplay(score=replayed_score, stale_decisions=tuple(stale_decisions))


def _score_with_edits_applied(*, score: Score, edits: tuple[ScoreEdit, ...]) -> Score:
    """Apply `edits` in order to a new score.

    Raises:
        StaleEditError: If an edit's target no longer exists or no longer fits the edit.
    """
    edited_score = score
    for edit in edits:
        edited_score = apply_score_edit(score=edited_score, edit=edit)
    return edited_score
