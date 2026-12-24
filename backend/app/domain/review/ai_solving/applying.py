"""Apply the stored AI resolutions to a score and to its review issues."""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.bar_lengths import BarLengths
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.corrected_score import AutomaticCorrections
from app.domain.review.model.edits import KeepAsRead, ScoreEdit
from app.domain.review.model.issue_id import IssueId, issue_id_for_element
from app.domain.review.model.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId, event_id_of_element
from app.domain.score.model.score import Score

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


def _events_claimed_by_user(
    *, resolutions: tuple[Resolution, ...], user_changes: UserChanges
) -> set[ElementId]:
    """Return the notes the user edited or took a change of back.

    They are claimed before anything is applied: a later judgement, which comes first, must
    not change a note the user took back.
    """
    claimed_events = {event_id_of_element(element) for element in user_changes.edited_element_ids}
    claimed_events |= {
        event_id_of_element(edit.element_id)
        for resolution in resolutions
        if _correction_issue_id(resolution) in user_changes.undone_issue_ids
        for edit in resolution.edits
    }
    return claimed_events


def apply_ai_resolutions(
    *, score: Score, resolutions: tuple[Resolution, ...], user_changes: UserChanges
) -> AutomaticCorrections:
    """Make the AI's changes that are not left to the user, each with an entry that undoes it.

    One note or chord is changed at most once. An undone change still counts, so undoing it
    never lets another change of the same note take its place. A change that would make a bar
    add up less well than before is not made; its issue stays.
    """
    if not resolutions:
        return AutomaticCorrections(score=score, issues=())
    corrected_score = score
    bar_lengths = BarLengths(score=score)
    issues: list[ReviewIssue] = []
    handled_issue_ids: set[IssueId] = set()
    applied_edits: set[ScoreEdit] = set()
    claimed_events = _events_claimed_by_user(resolutions=resolutions, user_changes=user_changes)
    for resolution in resolutions:
        if resolution.is_left_to_user or not resolution.edits:
            continue
        issue_id = _correction_issue_id(resolution)
        events = {event_id_of_element(edit.element_id) for edit in resolution.edits}
        if issue_id in user_changes.undone_issue_ids:
            handled_issue_ids.update(_answered_issue_ids(resolution))
            continue
        if set(resolution.edits) <= applied_edits:
            handled_issue_ids.update(_answered_issue_ids(resolution))
            continue
        if events & claimed_events:
            continue
        fix = SuggestedFix(description="The AI's change", edits=resolution.edits)
        try:
            changed_score = apply_suggested_fix(score=corrected_score, fix=fix)
        except StaleEditError:
            continue
        if bar_lengths.worsens(before=corrected_score, after=changed_score, edits=fix.edits):
            continue
        corrected_score = changed_score
        claimed_events |= events
        applied_edits.update(resolution.edits)
        handled_issue_ids.update(_answered_issue_ids(resolution))
        issues.append(_correction_issue(resolution=resolution, issue_id=issue_id))
    return AutomaticCorrections(
        score=corrected_score,
        issues=tuple(issues),
        handled_issue_ids=frozenset(handled_issue_ids),
        changed_event_ids=frozenset(claimed_events),
    )


def _answered_issue_ids(resolution: Resolution) -> tuple[IssueId, ...]:
    return () if resolution.issue_id is None else (resolution.issue_id,)


def resolved_issues(
    *,
    issues: tuple[ReviewIssue, ...],
    resolutions: tuple[Resolution, ...],
    corrections: AutomaticCorrections,
) -> tuple[ReviewIssue, ...]:
    """Settle the issues the AI answered, and put its change first on those left to the user.

    An issue whose change was applied is dropped: its correction entry stands for it. One
    whose change could not be applied stays a case.
    """
    resolutions_by_issue = {
        resolution.issue_id: resolution
        for resolution in resolutions
        if resolution.issue_id is not None
    }
    resolved: list[ReviewIssue] = []
    for issue in issues:
        resolution = resolutions_by_issue.get(issue.issue_id)
        if issue.issue_id in corrections.handled_issue_ids:
            continue
        if resolution is None:
            resolved.append(issue)
        elif resolution.is_left_to_user and not _touches_changed_event(resolution, corrections):
            resolved.append(_with_ai_suggestion(issue=issue, resolution=resolution))
        elif not resolution.edits:
            resolved.append(_kept_as_read(issue=issue, resolution=resolution))
        else:
            resolved.append(issue)
    return tuple(resolved)


def _touches_changed_event(resolution: Resolution, corrections: AutomaticCorrections) -> bool:
    return any(
        event_id_of_element(edit.element_id) in corrections.changed_event_ids
        for edit in resolution.edits
    )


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
    is_from_sheet = resolution.sheet_source_number is not None
    compared_with = "the page and the part sheet" if is_from_sheet else "the page"
    return ReviewIssue(
        issue_id=issue_id,
        check_name=AI_SOLVED_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=resolution.element_id,
        message=f"{prefix}The AI changed this after comparing it with {compared_with}.",
        suggested_action=SuggestedFix(description="Undo: keep what was read", edits=(undo,)),
        is_pre_corrected=True,
    )
