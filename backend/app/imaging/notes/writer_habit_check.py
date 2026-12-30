"""Review layer: show the notes a writer is often misread on, if their head cannot be measured.

The note head check flags a head that sits elsewhere than its pitch says, and stays quiet about
a head it cannot measure. For notes that look like one of the writer's habits (see
`app.domain.learning.misreads`) that silence is not enough, so they are shown too. A head that
can be measured is left to the note head check.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import anyio.to_thread

from app.domain.learning.habit_descriptions import describe_habit
from app.domain.learning.misreads import MisreadKind
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_reading
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.instruments.staff_position import pitch_at_staff_position, staff_position
from app.domain.score.model.score import Score
from app.domain.score.views.clef_in_force import NoteWithClef, notes_with_clefs
from app.imaging.notes.note_head_check import measured_position_on_page, notes_with_their_own_box
from app.imaging.pixels.page_analysis import AnalyzedPage

WRITER_HABIT_CHECK_NAME = "writer_habit"
WRITER_HABIT_FINDING_KEY = "position"


@dataclass(frozen=True, slots=True, kw_only=True)
class WriterHabitLayer:
    """Shows unmeasurable notes that look like a habit. Implements the `ReviewLayer` protocol.

    Attributes:
        habits: The writer's habits.
        pages: The analyzed page images by page number. Pages missing here are not checked.
    """

    habits: frozenset[MisreadKind]
    pages: Mapping[int, AnalyzedPage]

    @property
    def name(self) -> str:
        """The layer's name for logs and metrics: `writer_habit`."""
        return WRITER_HABIT_CHECK_NAME

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Measure the notes in a worker thread, because image analysis is CPU work."""
        return await anyio.to_thread.run_sync(self.issues_of_score, score)

    def issues_of_score(self, score: Score) -> tuple[ReviewIssue, ...]:
        """One issue per unmeasurable note read where a habit would put it, in score order."""
        issues: list[ReviewIssue] = []
        for note_with_clef in _notes_of_score(score):
            habit = self._habit_behind(note_with_clef)
            if habit is not None and self._is_unmeasurable(note_with_clef):
                issues.append(_habit_issue(note_with_clef=note_with_clef, habit=habit))
        return tuple(issues)

    def _habit_behind(self, note_with_clef: NoteWithClef) -> MisreadKind | None:
        read_position = staff_position(pitch=note_with_clef.note.pitch, clef=note_with_clef.clef)
        for habit in sorted(self.habits):
            if habit.read_position == read_position:
                return habit
        return None

    def _is_unmeasurable(self, note_with_clef: NoteWithClef) -> bool:
        """Whether the head is on a page that can be read, and still cannot be measured."""
        note = note_with_clef.note
        page = self.pages.get(note.provenance.page_number)
        if page is None:
            return False
        if note not in notes_with_their_own_box(note_with_clef.timed_note.event):
            return True
        return measured_position_on_page(note=note, page=page) is None


def _notes_of_score(score: Score) -> Iterator[NoteWithClef]:
    for part in score.parts:
        yield from notes_with_clefs(part)


def _habit_issue(*, note_with_clef: NoteWithClef, habit: MisreadKind) -> ReviewIssue:
    note = note_with_clef.note
    suggested_pitch = pitch_at_staff_position(
        position=habit.written_position,
        clef=note_with_clef.clef,
        key_signature=note_with_clef.key_signature,
    )
    replacement = NoteReading(
        pitch=suggested_pitch, duration=note.duration, tied_to_next=note.tied_to_next
    )
    edit = ReplaceEvent(element_id=note.element_id, replacement=replacement)
    fix = SuggestedFix(description=f"Change to {describe_reading(replacement)}", edits=(edit,))
    issue_id = issue_id_for_element(
        check_name=WRITER_HABIT_CHECK_NAME,
        target_id=note.element_id,
        finding_key=WRITER_HABIT_FINDING_KEY,
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=WRITER_HABIT_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        position=note_with_clef.timed_note.position,
        message=f"{describe_habit(habit)} This head cannot be measured, so please check it.",
        suggested_action=fix,
    )
