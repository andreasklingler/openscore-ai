"""Review layer: flag notes whose head sits on another line or space than their pitch says.

The AI sometimes reads a note one line or space too high or too low. This layer measures each
note head on the page image (`note_heads.py`) and compares the measured staff position with the
position of the note's pitch under the clef in force. It never changes a note: it raises an
issue with the measured pitch as a suggested fix, and the user decides.

A filled head outside the staff is read by counting its short lines instead (`ledger_lines.py`),
because hand-written spacing there is too uneven to measure.

Two findings, both with the same finding key, so an issue keeps its id whatever the pitch is:

- the head clearly sits on another position ("wrong position"): the fix is the measured pitch;
- the head lies between the note's position and a neighbour ("unclear"): the fix is the
  neighbour.

Notes without a clef in force, on a page without an image, outside every staff, or whose head can't
be measured (see `measured_staff_position`) are skipped rather than guessed.
"""

import math
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import anyio.to_thread

from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_pitch, describe_reading
from app.domain.score.basics.duration import NoteValue
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import BoundingBox, NoteReading
from app.domain.score.instruments.staff_position import pitch_at_staff_position, staff_position
from app.domain.score.model.events import Chord, Event, Note, notes_of_event
from app.domain.score.model.score import Part, Score
from app.domain.score.views.clef_in_force import NoteWithClef, notes_with_clefs
from app.imaging.notes.ledger_lines import read_outside_note
from app.imaging.notes.note_heads import PixelBox, measured_staff_position, staff_of_box
from app.imaging.pixels.page_analysis import AnalyzedPage, PageSize

NOTE_HEAD_CHECK_NAME = "note_head_position"
NOTE_HEAD_FINDING_KEY = "position"
"""One key for both findings: the id must not change when the pitch changes."""

DEFAULT_UNCLEAR_DISTANCE = 0.75
"""A head this many staff positions or more away from the note's position is flagged.

Equal to the wrong position distance, so by default only heads on another position are flagged:
on the first real pages, heads 0.4 to 0.7 positions off were mostly read right, because
hand-drawn heads are often off-center and the AI's boxes are rough.
"""

DEFAULT_WRONG_POSITION_DISTANCE = 0.75
"""A head this many staff positions or more away sits on another position, not between two."""


HALF_A_POSITION = 0.5

HOLLOW_NOTE_VALUES = frozenset({NoteValue.WHOLE, NoteValue.HALF})


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteHeadCheckSettings:
    """When a measured head counts as unclear or as on another position.

    Attributes:
        unclear_distance: Distances from this on are flagged as unclear.
        wrong_position_distance: Distances from this on are flagged as another position.
    """

    unclear_distance: float = DEFAULT_UNCLEAR_DISTANCE
    wrong_position_distance: float = DEFAULT_WRONG_POSITION_DISTANCE

    def __post_init__(self) -> None:
        """Check that the thresholds are ordered and that a wrong position is a real one.

        Below half a position, the nearest measured position would be the read one, and the
        suggested fix would change nothing.
        """
        if not 0 < self.unclear_distance <= self.wrong_position_distance:
            message = "need 0 < unclear_distance <= wrong_position_distance"
            raise ValueError(message)
        if self.wrong_position_distance <= HALF_A_POSITION:
            message = "wrong_position_distance must be above half a staff position"
            raise ValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteHeadPositionLayer:
    """Measures every note head on its page. Implements the `ReviewLayer` protocol.

    Attributes:
        settings: When a measured head is flagged.
        pages: The analyzed page images by page number. Pages missing here are not checked.
    """

    settings: NoteHeadCheckSettings
    pages: Mapping[int, AnalyzedPage]

    @property
    def name(self) -> str:
        """The layer's name for logs and metrics: `note_head_position`."""
        return NOTE_HEAD_CHECK_NAME

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Measure the notes in a worker thread, because image analysis is CPU work."""
        return await anyio.to_thread.run_sync(self.issues_of_score, score)

    def issues_of_score(self, score: Score) -> tuple[ReviewIssue, ...]:
        """Measure every note and return one issue per note whose head is elsewhere.

        Args:
            score: The score to check.

        Returns:
            The issues found, in score order.
        """
        issues: list[ReviewIssue] = []
        for part in score.parts:
            for note_to_measure in _notes_to_measure(part):
                issue = self._issue_of_note(note_to_measure)
                if issue is not None:
                    issues.append(issue)
        return tuple(issues)

    def _issue_of_note(self, note_to_measure: NoteWithClef) -> ReviewIssue | None:
        note = note_to_measure.note
        page = self.pages.get(note.provenance.page_number)
        if page is None:
            return None
        measured_position = measured_position_on_page(note=note, page=page)
        if measured_position is None:
            return None
        read_position = staff_position(pitch=note_to_measure.note.pitch, clef=note_to_measure.clef)
        finding = finding_of_measurement(
            measured_position=measured_position,
            read_position=read_position,
            settings=self.settings,
        )
        if finding is None:
            return None
        suggested_pitch = pitch_at_staff_position(
            position=finding.suggested_position,
            clef=note_to_measure.clef,
            key_signature=note_to_measure.key_signature,
        )
        return _note_head_issue(
            note_to_measure=note_to_measure, finding=finding, suggested_pitch=suggested_pitch
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteHeadFinding:
    """What a measurement says about a note.

    Attributes:
        is_unclear: True if the head lies between the read position and a neighbour, False if it
            clearly sits on another position.
        suggested_position: The staff position the fix suggests.
    """

    is_unclear: bool
    suggested_position: int


def finding_of_measurement(
    *, measured_position: float, read_position: int, settings: NoteHeadCheckSettings
) -> NoteHeadFinding | None:
    """Compare a measured head with the note's read position.

    Args:
        measured_position: The head's measured staff position.
        read_position: The staff position of the note's pitch.
        settings: When a distance is flagged.

    Returns:
        None if the head fits the reading; otherwise the finding with the position to suggest.
    """
    distance = measured_position - read_position
    if abs(distance) < settings.unclear_distance:
        return None
    if abs(distance) < settings.wrong_position_distance:
        neighbour_position = read_position + int(math.copysign(1, distance))
        return NoteHeadFinding(is_unclear=True, suggested_position=neighbour_position)
    nearest_position = math.floor(measured_position + 0.5)
    return NoteHeadFinding(is_unclear=False, suggested_position=nearest_position)


def measured_position_on_page(*, note: Note, page: AnalyzedPage) -> float | None:
    """The staff position of the head in the note's box, `None` if it cannot be measured."""
    box = pixel_box_on_page(bounding_box=note.provenance.bounding_box, page_size=page.size)
    if note.duration.note_value not in HOLLOW_NOTE_VALUES:
        outside_note = read_outside_note(ink=page.ink, staves=page.staves, box=box)
        if outside_note is not None:
            return outside_note.position
    staff = staff_of_box(staves=page.staves, box=box)
    if staff is None:
        return None
    return measured_staff_position(ink=page.ink, staff=staff, box=box)


def pixel_box_on_page(*, bounding_box: BoundingBox, page_size: PageSize) -> PixelBox:
    """Turn a box relative to the page (0 to 1) into pixels of the page image.

    Args:
        bounding_box: The box as the AI gave it.
        page_size: The page image's size in pixels.
    """
    return PixelBox(
        left=math.floor(bounding_box.x0 * page_size.width),
        top=math.floor(bounding_box.y0 * page_size.height),
        right=math.ceil(bounding_box.x1 * page_size.width),
        bottom=math.ceil(bounding_box.y1 * page_size.height),
    )


def _notes_to_measure(part: Part) -> Iterator[NoteWithClef]:
    for note_with_clef in notes_with_clefs(part):
        own_box_notes = notes_with_their_own_box(note_with_clef.timed_note.event)
        if note_with_clef.note in own_box_notes:
            yield note_with_clef


def notes_with_their_own_box(event: Event) -> tuple[Note, ...]:
    """The notes of an event whose box can show one head.

    A chord note that shares its box with another note of the chord is left out: the box holds
    two heads, so the measurement could not tell which one is this note's.
    """
    notes = notes_of_event(event)
    if not isinstance(event, Chord):
        return notes
    box_counts = Counter(note.provenance.bounding_box for note in notes)
    return tuple(note for note in notes if box_counts[note.provenance.bounding_box] == 1)


def _note_head_issue(
    *, note_to_measure: NoteWithClef, finding: NoteHeadFinding, suggested_pitch: Pitch
) -> ReviewIssue:
    note = note_to_measure.note
    read_pitch = describe_pitch(note.pitch)
    if finding.is_unclear:
        message = (
            f"The note head of this {read_pitch} lies between two lines or spaces; it may be "
            f"{describe_pitch(suggested_pitch)}."
        )
    else:
        message = (
            f"The note head of this {read_pitch} sits where {describe_pitch(suggested_pitch)} "
            "is written. Please check its pitch."
        )
    replacement = NoteReading(
        pitch=suggested_pitch, duration=note.duration, tied_to_next=note.tied_to_next
    )
    edit = ReplaceEvent(element_id=note.element_id, replacement=replacement)
    fix = SuggestedFix(description=f"Change to {describe_reading(replacement)}", edits=(edit,))
    issue_id = issue_id_for_element(
        check_name=NOTE_HEAD_CHECK_NAME,
        target_id=note.element_id,
        finding_key=NOTE_HEAD_FINDING_KEY,
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=NOTE_HEAD_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        position=note_to_measure.timed_note.position,
        message=message,
        suggested_action=fix,
    )
