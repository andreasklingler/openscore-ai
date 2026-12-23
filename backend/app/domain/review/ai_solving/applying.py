"""Apply the stored AI resolutions to a score and to its review issues."""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.apply_fix import StaleEditError, apply_suggested_fix
from app.domain.review.corrected_score import AutomaticCorrections
from app.domain.review.edits import KeepAsRead
from app.domain.review.issue_id import IssueId, issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.element_id import ElementId
from app.domain.score.score import Score

AI_SOLVED_CHECK_NAME = "ai_solved"
UNSURE_PREFIX = "Unsure: "


@dataclass(frozen=True, slots=True, kw_only=True)
class UserChanges:
    """What the user has done that the AI's changes must not undo.

    Attributes:
        undone_issue_ids: Automatic corrections the user took back.
        edited_element_ids: Elements the user changed by accepting a fix.
    """

    undone_issue_ids: frozenset[IssueId] = frozenset()
    edited_element_ids: frozenset[ElementId] = frozenset()


def apply_ai_resolutions(
    *, score: Score, resolutions: tuple[Resolution, ...], user_changes: UserChanges
) -> AutomaticCorrections:
    """Make the AI's changes that are not left to the user, each with an entry that undoes it."""
    corrected_score = score
    issues: list[ReviewIssue] = []
    changed_element_ids = set(user_changes.edited_element_ids)
    for resolution in resolutions:
        if resolution.is_left_to_user or not resolution.edits:
            continue
        issue_id = _correction_issue_id(resolution)
        element_ids = {edit.element_id for edit in resolution.edits}
        if issue_id in user_changes.undone_issue_ids or element_ids & changed_element_ids:
            continue
        fix = SuggestedFix(description="The AI's change", edits=resolution.edits)
        try:
            corrected_score = apply_suggested_fix(score=corrected_score, fix=fix)
        except StaleEditError:
            continue
        changed_element_ids |= element_ids
        issues.append(_correction_issue(resolution=resolution, issue_id=issue_id))
    return AutomaticCorrections(score=corrected_score, issues=tuple(issues))


def resolved_issues(
    *, issues: tuple[ReviewIssue, ...], resolutions: tuple[Resolution, ...]
) -> tuple[ReviewIssue, ...]:
    """Settle the issues the AI answered, and put its change first on those left to the user.

    An issue whose change was applied is dropped: its correction entry stands for it.
    """
    resolutions_by_issue = {
        resolution.issue_id: resolution
        for resolution in resolutions
        if resolution.issue_id is not None
    }
    resolved: list[ReviewIssue] = []
    for issue in issues:
        resolution = resolutions_by_issue.get(issue.issue_id)
        if resolution is None:
            resolved.append(issue)
        elif resolution.is_left_to_user:
            resolved.append(_with_ai_suggestion(issue=issue, resolution=resolution))
        elif not resolution.edits:
            resolved.append(_kept_as_read(issue=issue, resolution=resolution))
    return tuple(resolved)


def _with_ai_suggestion(*, issue: ReviewIssue, resolution: Resolution) -> ReviewIssue:
    if not resolution.edits:
        return issue
    suggestion = SuggestedFix(description="The AI's suggestion", edits=resolution.edits)
    other_fixes = tuple(fix for fix in issue.offered_fixes() if fix.edits != resolution.edits)
    return replace(issue, suggested_action=suggestion, other_fixes=other_fixes)


def _kept_as_read(*, issue: ReviewIssue, resolution: Resolution) -> ReviewIssue:
    is_unsure = resolution.certainty is Certainty.UNSURE
    prefix = UNSURE_PREFIX if is_unsure else ""
    return replace(
        issue,
        message=f"{prefix}Kept as read by the AI. {issue.message}",
        is_settled=True,
        is_unsure=is_unsure,
    )


def _correction_issue_id(resolution: Resolution) -> IssueId:
    origin = "harmony" if resolution.issue_id is None else resolution.issue_id.replace(":", ".")
    return issue_id_for_element(
        check_name=AI_SOLVED_CHECK_NAME, target_id=resolution.element_id, finding_key=origin
    )


def _correction_issue(*, resolution: Resolution, issue_id: IssueId) -> ReviewIssue:
    is_unsure = resolution.certainty is Certainty.UNSURE
    prefix = UNSURE_PREFIX if is_unsure else ""
    undo = KeepAsRead(element_id=resolution.element_id)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=AI_SOLVED_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=resolution.element_id,
        message=f"{prefix}The AI changed this after comparing it with the page.",
        suggested_action=SuggestedFix(description="Undo: keep what was read", edits=(undo,)),
        is_pre_corrected=True,
        is_unsure=is_unsure,
    )
