"""Stored review decisions: what the user decided on which issue, on which score version.

A decision on an element, measure or part issue is final in v1. An accepted decision keeps the
exact edits that were applied, so a page retry can replay what the user accepted instead of
working the fix out again.
"""

from dataclasses import dataclass
from typing import assert_never

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion, next_score_version
from app.domain.review.model.edits.bar_edit_types import SetVoice
from app.domain.review.model.edits.score_edit import ScoreEdit, voice_id_of_edit
from app.domain.review.model.issues.issue_id import IssueId, is_issue_of_check, parts_of_issue_id
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.score.basics.element_id import ElementId, VoiceId
from app.domain.shared.validation import InvalidDomainValueError


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedDecision:
    """One decision of the user, as it is stored.

    Attributes:
        job_id: The job whose review it belongs to.
        issue_id: The issue decided on.
        kind: Accept the suggested fix, or keep the score as it is.
        seen_score_version: The score version the user was looking at.
        produced_score_version: The version the accepted fix was saved as: the one after
            `seen_score_version`. `None` for keep.
        accepted_edits: The edits that were applied, in order. Empty for keep.
    """

    job_id: JobId
    issue_id: IssueId
    kind: DecisionKind
    seen_score_version: ScoreVersion
    produced_score_version: ScoreVersion | None
    accepted_edits: tuple[ScoreEdit, ...]

    def __post_init__(self) -> None:
        """Check that an accept has a produced version and edits, and a keep has neither."""
        match self.kind:
            case DecisionKind.ACCEPT:
                self._require_accept_fields()
            case DecisionKind.KEEP:
                self._require_keep_fields()
            case _:
                assert_never(self.kind)

    def _require_accept_fields(self) -> None:
        expected_version = next_score_version(self.seen_score_version)
        if self.produced_score_version != expected_version:
            message = (
                f"an accept produces version {expected_version}, got {self.produced_score_version}"
            )
            raise InvalidDomainValueError(message)
        if not self.accepted_edits:
            message = "an accept stores the edits it applied"
            raise InvalidDomainValueError(message)

    def _require_keep_fields(self) -> None:
        if self.produced_score_version is not None or self.accepted_edits:
            message = "a keep changes nothing, so it has no produced version and no edits"
            raise InvalidDomainValueError(message)


USER_CORRECTION_CHECK_NAME = "user_correction"
"""The check name in the issue id of a note the user corrected without an issue."""


SHEET_MISTAKE_CHECK_NAME = "sheet_mistake"
"""The check name in the issue id of a note the user marked as wrong on the sheet itself."""


ACCEPTED_PROPOSAL_CHECK_NAME = "accepted_proposal"
"""The check name in the issue id of a proposal the user accepted."""


def is_user_correction(decision: RecordedDecision) -> bool:
    """Whether the user changed or marked a note themselves, rather than deciding on an issue."""
    is_change = is_issue_of_check(issue_id=decision.issue_id, check_name=USER_CORRECTION_CHECK_NAME)
    return is_change or is_sheet_mistake(decision) or is_accepted_proposal(decision)


def is_accepted_proposal(decision: RecordedDecision) -> bool:
    """Whether the user took over what a check proposed for one bar of a voice."""
    return is_issue_of_check(issue_id=decision.issue_id, check_name=ACCEPTED_PROPOSAL_CHECK_NAME)


def is_sheet_mistake(decision: RecordedDecision) -> bool:
    """Whether the user marked a note as a mistake of the sheet."""
    return is_issue_of_check(issue_id=decision.issue_id, check_name=SHEET_MISTAKE_CHECK_NAME)


def is_put_back(decision: RecordedDecision) -> bool:
    """Whether the user put a bar back to what it was before a change.

    Its last edit is the voice the user chose.
    """
    return bool(decision.accepted_edits) and isinstance(decision.accepted_edits[-1], SetVoice)


def sheet_mistake_element_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[ElementId]:
    """The notes and rests marked as wrong on the sheet itself."""
    return frozenset(
        ElementId(parts_of_issue_id(decision.issue_id).subject)
        for decision in decisions
        if is_sheet_mistake(decision)
    )


def decided_on_issues(
    decisions: tuple[RecordedDecision, ...],
) -> tuple[RecordedDecision, ...]:
    """The decisions on issues, which is what the review counts as decided."""
    return tuple(decision for decision in decisions if not is_user_correction(decision))


def voices_corrected_by_user(decisions: tuple[RecordedDecision, ...]) -> frozenset[VoiceId]:
    """The bars of one voice in which the user corrected a note."""
    voice_ids: set[VoiceId] = set()
    for decision in decisions:
        if is_user_correction(decision):
            # One change may touch several bars, such as those of tied notes.
            edited_ids = map(voice_id_of_edit, decision.accepted_edits)
            voice_ids.update(voice_id for voice_id in edited_ids if voice_id is not None)
    return frozenset(voice_ids)


def decided_issue_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[IssueId]:
    """Return the ids of the issues that have a decision, which the review hides."""
    return frozenset(decision.issue_id for decision in decisions)


def accepted_issue_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[IssueId]:
    """The issues whose fix the user accepted."""
    return frozenset(
        decision.issue_id for decision in decisions if decision.kind is DecisionKind.ACCEPT
    )
