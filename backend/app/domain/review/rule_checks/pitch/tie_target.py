"""Check: a tie must lead to a note of the same pitch.

A tie joins two notes of the same pitch into one longer sound. A tie into a rest, into another
pitch or into nothing is a misreading, and the exporter leaves it out.
"""

from dataclasses import dataclass
from typing import assert_never

from app.domain.review.model.edits.note_edit_types import RemoveTie
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import describe_pitch
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
    notes_and_rests_of_event,
    notes_of_event,
)
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine

TIE_TARGET_CHECK_NAME = "tie_target"
TIE_TARGET_FINDING_KEY = "tie"


@dataclass(frozen=True, slots=True, kw_only=True)
class _TiedNote:
    """A note with a tie, and the event the tie leads to.

    Attributes:
        timed_note: The tied note, placed in time.
        note: The same note, typed as `Note`.
        next_timed_event: The next event of its voice line, `None` at the end of the line.
    """

    timed_note: TimedEvent
    note: Note
    next_timed_event: TimedEvent | None


def check_tie_target(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find ties that lead to a rest, to a different pitch or to nothing.

    Ties next to a failed page are skipped, because the missing page may hold the target.
    The fix removes the tie.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per broken tie, on the tied note.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        issues.extend(_issues_of_part(context=context, part_views=part_views))
    return tuple(issues)


def _issues_of_part(*, context: CheckContext, part_views: PartViews) -> list[ReviewIssue]:
    issues: list[ReviewIssue] = []
    for tied_note in _tied_notes(part_views):
        is_target_maybe_missing = _is_next_to_failed_page(
            context=context, part_views=part_views, tied_note=tied_note
        )
        problem = _tie_problem(tied_note)
        if problem is not None and not is_target_maybe_missing:
            issues.append(_broken_tie_issue(tied_note=tied_note, problem=problem))
    return issues


def _tied_notes(part_views: PartViews) -> list[_TiedNote]:
    tied_notes: list[_TiedNote] = []
    for voice_line in part_views.voice_lines:
        tied_notes.extend(_tied_notes_of_line(voice_line))
    return tied_notes


def _tied_notes_of_line(voice_line: TimedVoiceLine) -> list[_TiedNote]:
    tied_notes: list[_TiedNote] = []
    for voice_in_measure in voice_line.measures:
        for timed_event in voice_in_measure.events:
            tied_notes.extend(
                _TiedNote(
                    timed_note=timed_event,
                    note=note,
                    next_timed_event=voice_line.next_event_after(timed_event),
                )
                for note in notes_of_event(timed_event.event)
                if note.tied_to_next
            )
    return tied_notes


def _is_next_to_failed_page(
    *, context: CheckContext, part_views: PartViews, tied_note: _TiedNote
) -> bool:
    """Where the tie leads nowhere, the next measure's page (if any) is where it should land."""
    tied_page_number = tied_note.note.provenance.page_number
    target_page_number = _page_number_where_tie_lands(part_views=part_views, tied_note=tied_note)
    return context.has_failed_page_between(
        earlier_page_number=tied_page_number, later_page_number=target_page_number
    )


def _page_number_where_tie_lands(*, part_views: PartViews, tied_note: _TiedNote) -> int | None:
    if tied_note.next_timed_event is not None:
        next_elements = notes_and_rests_of_event(tied_note.next_timed_event.event)
        return next_elements[0].provenance.page_number
    next_measure_index = tied_note.timed_note.position.measure_index + 1
    measures = part_views.part.measures
    if next_measure_index >= len(measures):
        return None
    return measures[next_measure_index].provenance.page_number


def _tie_problem(tied_note: _TiedNote) -> str | None:
    """Return what is wrong with the tie, as a message, or `None` when it is fine."""
    next_timed_event = tied_note.next_timed_event
    if next_timed_event is None:
        return "This note is tied, but no note follows it in its voice."
    next_event = next_timed_event.event
    match next_event:
        case Rest():
            return "This note is tied to a rest. A tie only joins notes of the same pitch."
        case Note():
            if next_event.pitch == tied_note.note.pitch:
                return None
            return (
                f"This {describe_pitch(tied_note.note.pitch)} is tied to a "
                f"{describe_pitch(next_event.pitch)}. A tie only joins notes of the same pitch."
            )
        case Chord():
            if any(note.pitch == tied_note.note.pitch for note in next_event.notes):
                return None
            return (
                f"This {describe_pitch(tied_note.note.pitch)} is tied to a chord without that "
                "pitch. A tie only joins notes of the same pitch."
            )
        case _:
            assert_never(next_event)


def _broken_tie_issue(*, tied_note: _TiedNote, problem: str) -> ReviewIssue:
    note = tied_note.note
    issue_id = issue_id_for_element(
        check_name=TIE_TARGET_CHECK_NAME,
        target_id=note.element_id,
        finding_key=TIE_TARGET_FINDING_KEY,
    )
    remove_tie = RemoveTie(element_id=note.element_id)
    fix = SuggestedFix(description="Remove the tie", edits=(remove_tie,))
    return ReviewIssue(
        issue_id=issue_id,
        check_name=TIE_TARGET_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        position=tied_note.timed_note.position,
        message=problem,
        suggested_action=fix,
        # A tie between two different pitches is a slur or a slip of the pen; no export has it.
        is_settled=_leads_to_another_pitch(tied_note),
    )


def _leads_to_another_pitch(tied_note: _TiedNote) -> bool:
    """Whether the next notes are on other lines or spaces than the tied one.

    A target that differs only by its accidental stays a case: it is often a misread sign.
    """
    next_timed_event = tied_note.next_timed_event
    if next_timed_event is None or isinstance(next_timed_event.event, Rest):
        return False
    tied_pitch = tied_note.note.pitch
    return all(
        (note.pitch.step, note.pitch.octave) != (tied_pitch.step, tied_pitch.octave)
        for note in notes_of_event(next_timed_event.event)
    )
