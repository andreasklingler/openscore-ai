"""Check: notes far above or below the staff are probably misread.

Handwritten music rarely needs many ledger lines, while a misread octave or clef easily puts a
note far off the staff.
"""

from dataclasses import dataclass

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.descriptions import describe_pitch
from app.domain.score.events import Note
from app.domain.score.signatures import Clef
from app.domain.score.staff_position import (
    TOP_LINE_POSITION,
    ledger_lines_outside_staff,
    staff_position,
)
from app.domain.score.views.timed_events import TimedEvent

EXTREME_PITCH_CHECK_NAME = "extreme_pitch"
EXTREME_PITCH_FINDING_KEY = "range"


@dataclass(frozen=True, slots=True, kw_only=True)
class _NoteOnStaff:
    """A note with the clef in force on its staff.

    Attributes:
        timed_note: The note, placed in time.
        note: The same note, typed as `Note`.
        clef: The clef in force on the staff the note is written on.
    """

    timed_note: TimedEvent
    note: Note
    clef: Clef


def check_extreme_pitch(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find notes that need more ledger lines than `max_ledger_lines`, above or below the staff.

    Notes on a staff without a clef in force are skipped; `check_missing_start_signatures`
    reports the missing clef. No fix is offered: the right pitch is unknown.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per note out of range.
    """
    max_ledger_lines = context.settings.max_ledger_lines
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        for note_on_staff in _notes_with_clef(part_views):
            position = staff_position(pitch=note_on_staff.note.pitch, clef=note_on_staff.clef)
            if ledger_lines_outside_staff(position) > max_ledger_lines:
                issue = _out_of_range_issue(note_on_staff=note_on_staff, position=position)
                issues.append(issue)
    return tuple(issues)


def _notes_with_clef(part_views: PartViews) -> list[_NoteOnStaff]:
    notes_on_staff: list[_NoteOnStaff] = []
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            signatures = part_views.signatures_per_measure[voice_in_measure.measure_index]
            clef = signatures.clef_on_staff(voice_in_measure.staff_number)
            if clef is None:
                continue
            for timed_event in voice_in_measure.events:
                event = timed_event.event
                if isinstance(event, Note):
                    note_on_staff = _NoteOnStaff(timed_note=timed_event, note=event, clef=clef)
                    notes_on_staff.append(note_on_staff)
    return notes_on_staff


def _out_of_range_issue(*, note_on_staff: _NoteOnStaff, position: int) -> ReviewIssue:
    note = note_on_staff.note
    issue_id = issue_id_for_element(
        check_name=EXTREME_PITCH_CHECK_NAME,
        target_id=note.element_id,
        finding_key=EXTREME_PITCH_FINDING_KEY,
    )
    ledger_lines = ledger_lines_outside_staff(position)
    direction = "above" if position > TOP_LINE_POSITION else "below"
    message = (
        f"This {describe_pitch(note.pitch)} needs {ledger_lines} ledger lines {direction} the "
        "staff. Please check its pitch and the clef."
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=EXTREME_PITCH_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        position=note_on_staff.timed_note.position,
        message=message,
    )
