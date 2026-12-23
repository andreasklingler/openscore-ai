"""Check: notes that sound together in a system are printed under each other.

Where one stands clearly to the side, a note length before it was probably misread. The check
relies on how precise the AI's boxes are, which is not measured yet (assumption A4), so it is
off unless a tolerance is set.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from statistics import median

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext
from app.domain.score.events import Note, notes_and_rests_of_event
from app.domain.score.measure import Measure
from app.domain.score.provenance import ProvenanceOrigin
from app.domain.score.score_position import MEASURE_START, ScorePosition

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
class _PlacedNote:
    """Where the note that starts at an onset is printed in one part."""

    part_index: int
    measure: Measure
    x_center: float


def check_note_alignment(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find, per system, the first measure where notes that start together are not aligned.

    Only notes of different parts are compared, by the middle of their boxes. Only the first
    such measure of a system is reported: a wrong length shifts everything after it.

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
        if onset.place in issues_by_place:
            continue
        outlier = _outlier(placed_notes=notes_by_onset[onset], tolerance=tolerance)
        if outlier is not None:
            issues_by_place[onset.place] = _alignment_issue(outlier.measure)
    return tuple(issues_by_place.values())


def _notes_by_onset(context: CheckContext) -> dict[_Onset, list[_PlacedNote]]:
    notes_by_onset: defaultdict[_Onset, list[_PlacedNote]] = defaultdict(list)
    for part_index in range(len(context.part_views)):
        for onset, placed_note in _placed_notes_of_part(context=context, part_index=part_index):
            notes_by_onset[onset].append(placed_note)
    return notes_by_onset


def _placed_notes_of_part(
    *, context: CheckContext, part_index: int
) -> Iterator[tuple[_Onset, _PlacedNote]]:
    part_views = context.part_views[part_index]
    measures_by_index = {measure.index: measure for measure in part_views.part.measures}
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            for timed_event in voice_in_measure.events:
                note = notes_and_rests_of_event(timed_event.event)[0]
                provenance = note.provenance
                is_printed_note = isinstance(note, Note) and (
                    provenance.origin is ProvenanceOrigin.READ
                )
                if not is_printed_note or provenance.system_number is None:
                    continue
                place = _SystemPlace(
                    page_number=provenance.page_number, system_number=provenance.system_number
                )
                box = provenance.bounding_box
                yield (
                    _Onset(
                        place=place,
                        measure_index=voice_in_measure.measure_index,
                        offset=timed_event.position.offset,
                    ),
                    _PlacedNote(
                        part_index=part_index,
                        measure=measures_by_index[voice_in_measure.measure_index],
                        x_center=(box.x0 + box.x1) / 2,
                    ),
                )


def _outlier(*, placed_notes: list[_PlacedNote], tolerance: float) -> _PlacedNote | None:
    """The note furthest from the others, if they are further apart than `tolerance`.

    Of two that are equally far off, the one higher in the score.
    """
    if len({placed_note.part_index for placed_note in placed_notes}) <= 1:
        return None
    x_centers = [placed_note.x_center for placed_note in placed_notes]
    if max(x_centers) - min(x_centers) <= tolerance:
        return None
    middle = median(x_centers)
    return max(
        placed_notes,
        key=lambda placed_note: round(abs(placed_note.x_center - middle), DISTANCE_DECIMALS),
    )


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
