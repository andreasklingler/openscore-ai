"""A score with automatic corrections, and the list entries that let the user undo them."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class AutomaticCorrections:
    """What the app corrected by itself.

    Attributes:
        score: The corrected score; the given one where nothing was corrected.
        issues: One issue per correction, which offers to undo it.
        handled_issue_ids: See below.
        changed_event_ids: See below.
    """

    score: Score
    issues: tuple[ReviewIssue, ...]
    handled_issue_ids: frozenset[IssueId] = frozenset()
    """Review issues an AI change answered, or the user undid: they are not shown again."""
    changed_event_ids: frozenset[ElementId] = frozenset()
    """Notes and chords the user or the AI changed: an older suggestion would take that back."""
    applied_ai_changes: tuple[tuple[ScoreEdit, ...], ...] = ()
    """The edits of each AI change that was made, which only exist in the shown score."""
    measured_element_ids_by_issue: Mapping[IssueId, frozenset[ElementId]] = field(
        default_factory=dict[IssueId, frozenset[ElementId]]
    )
    """Notes changed to the measured pitch against the AI, by the entry that says so."""
