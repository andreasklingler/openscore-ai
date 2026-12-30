"""Check: notes that sound together on the staves of a system are printed under each other.

Where one stands clearly to the side, a note length before it was probably misread. The check
relies on how precise the AI's boxes are, which is not measured yet (assumption A4), so it is
off unless a tolerance is set.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain
from statistics import median

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.model.events import Event, Note, notes_and_rests_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.views.timed_events import TimedEvent

NOTE_ALIGNMENT_CHECK_NAME = "note_alignment"
NOTE_ALIGNMENT_FINDING_KEY = "alignment"
DISTANCE_DECIMALS = 6
"""Decimals of a distance that count, so that rounding noise does not break a tie."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _SystemPlace:
    """A system on a page."""

    page_number: int
    system_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Onset:
    """A point in time within one system."""

    place: _SystemPlace
    measure_index: int
    offset: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class _Staff:
    """One staff on the page; the two parts of a split shared staff are on the same one."""

    part_id: ElementId
    staff_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlacedNote:
    """Where the leftmost note head that starts at an onset on a staff is printed."""

    staff: _Staff
    measure: Measure
    x_center: float


def check_note_alignment(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find, per system, the first measure where notes that start together are not aligned.

    Each staff counts with its leftmost note head, by the middle of its box: heads of one
    staff are set aside from each other on purpose. Only the first such measure of a system is
    reported: a wrong length shifts everything after it. With two staves, which of them is
    wrong can't be told, and the upper one is named.

    Args:
        context: The score, settings and views to check.

    Returns:
        At most one measure issue per system; none when no tolerance is set.
    """
    tolerance = context.settings.alignment_tolerance
    if tolerance is None:
        return ()
    notes_by_onset = _notes_by_onset(context)
    issues_by_place: dict[_SystemPlace, ReviewIssue] = {}
    for onset in sorted(notes_by_onset, key=lambda onset: (onset.measure_index, onset.offset)):
        is_system_reported = onset.place in issues_by_place
        outlier = _outlier(placed_notes=notes_by_onset[onset], tolerance=tolerance)
        if outlier is not None and not is_system_reported:
            issues_by_place[onset.place] = _alignment_issue(outlier.measure)
    return tuple(issues_by_place.values())


def _notes_by_onset(context: CheckContext) -> dict[_Onset, list[_PlacedNote]]:
    """The leftmost note of each staff at each onset, staves in score order."""
    notes_of_staves: defaultdict[_Onset, dict[_Staff, _PlacedNote]] = defaultdict(dict)
    placed = chain.from_iterable(map(_placed_notes_of_part, context.part_views))
    for onset, placed_note in placed:
        notes_of_staff = notes_of_staves[onset]
        leftmost = notes_of_staff.get(placed_note.staff)
        if leftmost is None or placed_note.x_center < leftmost.x_center:
            notes_of_staff[placed_note.staff] = placed_note
    return {onset: list(notes.values()) for onset, notes in notes_of_staves.items()}


def _placed_notes_of_part(part_views: PartViews) -> Iterator[tuple[_Onset, _PlacedNote]]:
    """Every printed note of a part, with when it starts and where its head stands."""
    part = part_views.part
    staff_part_id = part.element_id
    if part.shares_staff_with is not None:
        staff_part_id = min(part.element_id, part.shares_staff_with)
    measures_by_index = {measure.index: measure for measure in part.measures}
    voices = chain.from_iterable(voice_line.measures for voice_line in part_views.voice_lines)
    for voice_in_measure in voices:
        staff = _Staff(part_id=staff_part_id, staff_number=voice_in_measure.staff_number)
        measure = measures_by_index[voice_in_measure.measure_index]
        for timed_event in voice_in_measure.events:
            yield from _placed_notes_of_event(timed_event=timed_event, staff=staff, measure=measure)


def _placed_notes_of_event(
    *, timed_event: TimedEvent, staff: _Staff, measure: Measure
) -> Iterator[tuple[_Onset, _PlacedNote]]:
    """Only a note whose system is known can be compared with others."""
    for note in _printed_notes(timed_event.event):
        provenance = note.provenance
        if provenance.system_number is not None:
            place = _SystemPlace(
                page_number=provenance.page_number, system_number=provenance.system_number
            )
            onset = _Onset(
                place=place, measure_index=measure.index, offset=timed_event.position.offset
            )
            box = provenance.bounding_box
            x_center = (box.x0 + box.x1) / 2
            yield onset, _PlacedNote(staff=staff, measure=measure, x_center=x_center)


def _printed_notes(event: Event) -> Iterator[Note]:
    """The notes of the event that were read from the page; rests and padding are not."""
    for note_or_rest in notes_and_rests_of_event(event):
        is_read = note_or_rest.provenance.origin is ProvenanceOrigin.READ
        if isinstance(note_or_rest, Note) and is_read:
            yield note_or_rest


def _outlier(*, placed_notes: list[_PlacedNote], tolerance: float) -> _PlacedNote | None:
    """The note furthest from the others, if they are further apart than `tolerance`.

    Of two that are equally far off, the one higher in the score.
    """
    x_centers = [placed_note.x_center for placed_note in placed_notes]
    is_spread_out = len(x_centers) > 1 and max(x_centers) - min(x_centers) > tolerance
    if is_spread_out:
        middle = median(x_centers)
        return max(
            placed_notes,
            key=lambda placed_note: round(abs(placed_note.x_center - middle), DISTANCE_DECIMALS),
        )
    return None


def _alignment_issue(measure: Measure) -> ReviewIssue:
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=NOTE_ALIGNMENT_CHECK_NAME,
            target_id=measure.element_id,
            finding_key=NOTE_ALIGNMENT_FINDING_KEY,
        ),
        check_name=NOTE_ALIGNMENT_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=ScorePosition(measure_index=measure.index, offset=MEASURE_START),
        message=(
            "Notes that sound together are not printed under each other here. "
            "A note length in one of the staves may be wrong."
        ),
    )
