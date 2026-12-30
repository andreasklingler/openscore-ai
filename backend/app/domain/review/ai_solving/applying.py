"""Apply the stored AI resolutions to a score and to its review issues."""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.bar_lengths import BarLengths
from app.domain.review.ai_solving.proof import HarmonyProof, suggestion_issue
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits.note_edit_types import KeepAsRead
from app.domain.review.model.edits.score_edit import ScoreEdit, voice_id_of_edit
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.model.records.corrected_score import AutomaticCorrections
from app.domain.score.basics.element_id import ElementId, VoiceId, event_id_of_element
from app.domain.score.model.score import Score

AI_SOLVED_CHECK_NAME = "ai_solved"
UNSURE_PREFIX = "Unsure: "


@dataclass(frozen=True, slots=True, kw_only=True)
class UserChanges:
    """What the user has done that the AI's changes must not undo.

    Attributes:
        undone_issue_ids: Automatic corrections the user took back.
        edited_element_ids: Elements the user changed by accepting a fix.
        locked_voice_ids: Bars of one voice in which the user corrected a note themselves.
    """

    undone_issue_ids: frozenset[IssueId] = frozenset()
    edited_element_ids: frozenset[ElementId] = frozenset()
    locked_voice_ids: frozenset[VoiceId] = frozenset()


def _events_claimed_by_user(
    *, resolutions: tuple[Resolution, ...], user_changes: UserChanges
) -> set[ElementId]:
    """A note belongs to the user once they edited it or took a change of it back.

    These notes are claimed before anything is applied: a later judgement, which comes first,
    must not change a note the user took back.
    """
    claimed_events = {event_id_of_element(element) for element in user_changes.edited_element_ids}
    for resolution in resolutions:
        is_taken_back = _correction_issue_id(resolution) in user_changes.undone_issue_ids
        if is_taken_back:
            claimed_events.update(_events_changed_by(resolution))
    return claimed_events


def apply_ai_resolutions(
    *, score: Score, resolutions: tuple[Resolution, ...], user_changes: UserChanges
) -> AutomaticCorrections:
    """The app makes every AI change that is not the user's to decide, and each can be undone.

    A change after a harmony finding that is not proven is offered as a case instead.

    One note or chord is changed at most once. An undone change still counts, so undoing it
    never lets another change of the same note take its place. A change that would make a bar
    add up less well than before is not made; its issue stays. Nor is a change in a bar of a
    voice the user corrected themselves.
    """
    if not resolutions:
        return AutomaticCorrections(score=score, issues=())
    changes = _Changes(
        score=score,
        claimed_events=_events_claimed_by_user(resolutions=resolutions, user_changes=user_changes),
        locked_voice_ids=user_changes.locked_voice_ids,
    )
    bar_lengths = BarLengths(score=score)
    proof = HarmonyProof(
        score=score,
        edited_element_ids=user_changes.edited_element_ids,
        locked_voice_ids=user_changes.locked_voice_ids,
    )
    for resolution in _changes_for_the_app(resolutions):
        is_undone_by_user = _correction_issue_id(resolution) in user_changes.undone_issue_ids
        if is_undone_by_user or changes.has_made(resolution):
            changes.mark_answered(resolution)
        elif proof.is_proven(resolution):
            changes.try_change(resolution=resolution, bar_lengths=bar_lengths)
        else:
            changes.try_suggestion(resolution=resolution, bar_lengths=bar_lengths)
    return changes.corrections()


def _changes_for_the_app(resolutions: tuple[Resolution, ...]) -> list[Resolution]:
    """The resolutions that change something without asking the user."""
    changes: list[Resolution] = []
    for resolution in resolutions:
        has_edits = bool(resolution.edits)
        if has_edits and not resolution.is_left_to_user:
            changes.append(resolution)
    return changes


class _Changes:
    """The AI's changes made so far, and what they have settled."""

    def __init__(
        self, *, score: Score, claimed_events: set[ElementId], locked_voice_ids: frozenset[VoiceId]
    ) -> None:
        self.score = score
        self.locked_voice_ids = locked_voice_ids
        self.claimed_events = claimed_events
        self.suggested_events: set[ElementId] = set()
        self._issues: list[ReviewIssue] = []
        self._handled_issue_ids: set[IssueId] = set()
        self._applied_edits: set[ScoreEdit] = set()
        self.applied_changes: list[tuple[ScoreEdit, ...]] = []
        self._measured_element_ids: dict[IssueId, frozenset[ElementId]] = {}

    def has_made(self, resolution: Resolution) -> bool:
        return set(resolution.edits) <= self._applied_edits

    def try_change(self, *, resolution: Resolution, bar_lengths: BarLengths) -> None:
        """Record the change if it can be made."""
        changed_score = _score_with_change(
            resolution=resolution, changes=self, bar_lengths=bar_lengths
        )
        if changed_score is not None:
            self.record(resolution=resolution, changed_score=changed_score)

    def try_suggestion(self, *, resolution: Resolution, bar_lengths: BarLengths) -> None:
        """Leave the change to the user, unless it could not be made anyway.

        The note then takes no other change or suggestion.
        """
        changed_score = _score_with_change(
            resolution=resolution, changes=self, bar_lengths=bar_lengths
        )
        if changed_score is not None:
            self._issues.append(suggestion_issue(score=self.score, resolution=resolution))
            self.suggested_events |= _events_changed_by(resolution)

    def mark_answered(self, resolution: Resolution) -> None:
        if resolution.issue_id is not None:
            self._handled_issue_ids.add(resolution.issue_id)

    def record(self, *, resolution: Resolution, changed_score: Score) -> None:
        self.score = changed_score
        self.claimed_events |= _events_changed_by(resolution)
        self._applied_edits.update(resolution.edits)
        self.applied_changes.append(resolution.edits)
        self.mark_answered(resolution)
        entry = _correction_issue(resolution)
        if resolution.is_measured:
            changed_notes = frozenset(edit.element_id for edit in resolution.edits)
            self._measured_element_ids[entry.issue_id] = changed_notes
        self._issues.append(entry)

    def corrections(self) -> AutomaticCorrections:
        return AutomaticCorrections(
            score=self.score,
            issues=tuple(self._issues),
            handled_issue_ids=frozenset(self._handled_issue_ids),
            changed_event_ids=frozenset(self.claimed_events),
            applied_ai_changes=tuple(self.applied_changes),
            measured_element_ids_by_issue=self._measured_element_ids,
        )


def _is_in_locked_voice(*, resolution: Resolution, changes: _Changes) -> bool:
    """The AI changes nothing in a bar of a voice the user corrected a note in."""
    changed_voice_ids = {voice_id_of_edit(edit) for edit in resolution.edits}
    return bool(changed_voice_ids & changes.locked_voice_ids)


def _score_with_change(
    *, resolution: Resolution, changes: _Changes, bar_lengths: BarLengths
) -> Score | None:
    """The score with this change; None if the change must not or cannot be made."""
    taken_events = changes.claimed_events | changes.suggested_events
    is_note_already_claimed = bool(_events_changed_by(resolution) & taken_events)
    if is_note_already_claimed or _is_in_locked_voice(resolution=resolution, changes=changes):
        return None
    fix = SuggestedFix(description="The AI's change", edits=resolution.edits)
    try:
        changed_score = apply_suggested_fix(score=changes.score, fix=fix)
    except StaleEditError:
        return None
    makes_a_bar_worse = bar_lengths.worsens(
        before=changes.score, after=changed_score, edits=fix.edits
    )
    if makes_a_bar_worse:
        return None
    return changed_score


def _events_changed_by(resolution: Resolution) -> set[ElementId]:
    return {event_id_of_element(edit.element_id) for edit in resolution.edits}


def resolved_issues(
    *,
    issues: tuple[ReviewIssue, ...],
    resolutions: tuple[Resolution, ...],
    corrections: AutomaticCorrections,
) -> tuple[ReviewIssue, ...]:
    """An issue is gone once the AI's change has dealt with it: made, or undone by the user.

    The correction entry stands for a made change. An issue whose change could not be applied
    stays a case.
    """
    resolutions_by_issue = {
        resolution.issue_id: resolution
        for resolution in resolutions
        if resolution.issue_id is not None
    }
    resolved: list[ReviewIssue] = []
    for issue in issues:
        is_handled = issue.issue_id in corrections.handled_issue_ids
        resolution = resolutions_by_issue.get(issue.issue_id)
        if is_handled:
            continue
        if resolution is None:
            resolved.append(issue)
        else:
            resolved.append(
                _issue_after_ai(issue=issue, resolution=resolution, corrections=corrections)
            )
    return tuple(resolved)


def _issue_after_ai(
    *, issue: ReviewIssue, resolution: Resolution, corrections: AutomaticCorrections
) -> ReviewIssue:
    """A case left to the user suggests the AI's change, unless that note is already changed.

    An answer without a change keeps the note as read. Otherwise the issue stays as it was.
    """
    is_note_changed = bool(_events_changed_by(resolution) & corrections.changed_event_ids)
    is_suggested = resolution.is_left_to_user and not is_note_changed
    if is_suggested:
        return _with_ai_suggestion(issue=issue, resolution=resolution)
    if resolution.edits:
        return issue
    return _kept_as_read(issue=issue, resolution=resolution)


def _with_ai_suggestion(*, issue: ReviewIssue, resolution: Resolution) -> ReviewIssue:
    """The AI's change comes first among the fixes, if it offers one."""
    if resolution.edits:
        suggestion = SuggestedFix(description="The AI's suggestion", edits=resolution.edits)
        other_fixes = tuple(fix for fix in issue.offered_fixes() if fix.edits != resolution.edits)
        return replace(issue, suggested_action=suggestion, other_fixes=other_fixes)
    return issue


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


def _describe_origin(resolution: Resolution) -> str:
    """Who says the note is so."""
    if resolution.is_measured:
        return "Changed to the pitch the measured note head and another part agree on."
    is_from_sheet = resolution.sheet_source_number is not None
    compared_with = "the page and the part sheet" if is_from_sheet else "the page"
    return f"The AI changed this after comparing it with {compared_with}."


def _correction_issue(resolution: Resolution) -> ReviewIssue:
    is_unsure = resolution.certainty is Certainty.UNSURE
    prefix = UNSURE_PREFIX if is_unsure else ""
    undo = KeepAsRead(element_id=resolution.element_id)
    return ReviewIssue(
        issue_id=_correction_issue_id(resolution),
        check_name=AI_SOLVED_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=resolution.element_id,
        message=f"{prefix}{_describe_origin(resolution)}",
        suggested_action=SuggestedFix(description="Undo: keep what was read", edits=(undo,)),
        is_pre_corrected=True,
    )
