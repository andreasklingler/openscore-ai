"""One issue for a whole line where a part sheet and the score differ all the way through.

Where much of a line differs, one of the two was read wrong as a whole, for example a step too
low. Deciding note by note would take the user through dozens of cases with one cause.
"""

from dataclasses import dataclass
from itertools import groupby

from app.domain.part_sheets.fix_safety import (
    is_safe_fix,
)
from app.domain.review.model.edits import (
    ScoreEdit,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.score_position import (
    MEASURE_START,
    ScorePosition,
)
from app.domain.score.model.events import (
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)

LINE_FINDING_KEY = "line"
MINIMUM_DIFFERENCES_OF_A_LINE = 4
"""Fewer differences are quickly decided one by one."""
MINIMUM_SHARE_OF_A_LINE = 0.3
"""Differences per note or rest of the line, from which the line counts as differing."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteDifference:
    """The issue of one difference in the notes, and the score bar it is in."""

    issue: ReviewIssue
    measure_id: ElementId


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetOnScore:
    """A part sheet and the part of the score it is compared with."""

    score: Score
    part_id: ElementId
    source_number: int
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Line:
    """One line of the score's part: its bars in order."""

    measures: tuple[Measure, ...]

    def note_and_rest_count(self) -> int:
        """How many notes and rests the line holds."""
        return sum(
            len(notes_and_rests_of_event(event))
            for measure in self.measures
            for voice in measure.voices
            for event in voice.events
        )


def grouped_by_line(
    *, differences: list[NoteDifference], sheet_on_score: SheetOnScore
) -> list[ReviewIssue]:
    """Replace the differences of a line that differs much by one issue.

    Args:
        differences: The note differences of one sheet.
        sheet_on_score: The sheet and the part they were found on.

    Returns:
        The issues: one per line that differs much, the others as they were.
    """
    issues: list[ReviewIssue] = []
    for line in _lines(sheet_on_score):
        measure_ids = [measure.element_id for measure in line.measures]
        on_line = sorted(
            (found for found in differences if found.measure_id in measure_ids),
            key=lambda found: measure_ids.index(found.measure_id),
        )
        is_mostly_different = len(on_line) >= max(
            MINIMUM_DIFFERENCES_OF_A_LINE, MINIMUM_SHARE_OF_A_LINE * line.note_and_rest_count()
        )
        if is_mostly_different:
            issues.append(_line_issue(line=line, on_line=on_line, sheet_on_score=sheet_on_score))
        else:
            issues.extend(found.issue for found in on_line)
    return issues


def _lines(sheet_on_score: SheetOnScore) -> list[_Line]:
    (part,) = (
        part for part in sheet_on_score.score.parts if part.element_id == sheet_on_score.part_id
    )
    lines = groupby(
        part.measures,
        key=lambda measure: (measure.provenance.page_number, measure.provenance.system_number),
    )
    return [_Line(measures=tuple(measures)) for _, measures in lines]


def _line_issue(
    *, line: _Line, on_line: list[NoteDifference], sheet_on_score: SheetOnScore
) -> ReviewIssue:
    first = on_line[0]
    first_bar = next(measure for measure in line.measures if measure.element_id == first.measure_id)
    message = (
        f"Part sheet '{sheet_on_score.name}' differs from the score in {len(on_line)} places "
        f"on this line (bars {line.measures[0].index + 1} to {line.measures[-1].index + 1}). "
        "One of the two was probably read wrong."
    )
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=first.issue.check_name,
            target_id=first.measure_id,
            # The count is part of the id: what is left after taking some of the sheet's
            # reading is a new case, not the one already decided.
            finding_key=f"s{sheet_on_score.source_number}-{LINE_FINDING_KEY}{len(on_line)}",
        ),
        check_name=first.issue.check_name,
        level=IssueLevel.MEASURE,
        target_id=first.measure_id,
        page_number=first_bar.provenance.page_number,
        position=ScorePosition(measure_index=first_bar.index, offset=MEASURE_START),
        message=message,
        suggested_action=_fix_of_line(on_line=on_line, sheet_on_score=sheet_on_score),
        part_sheet_place=first.issue.part_sheet_place,
    )


def _fix_of_line(
    *, on_line: list[NoteDifference], sheet_on_score: SheetOnScore
) -> SuggestedFix | None:
    """Take the sheet's reading in every bar where all its changes together still fit."""
    edits: list[ScoreEdit] = []
    place_count = 0
    for measure_id, found_in_bar in groupby(on_line, key=lambda found: found.measure_id):
        fixes = [
            found.issue.suggested_action
            for found in found_in_bar
            if isinstance(found.issue.suggested_action, SuggestedFix)
        ]
        bar_edits = tuple(edit for fix in fixes for edit in fix.edits)
        if not bar_edits:
            continue
        bar_fix = SuggestedFix(description="Take the sheet's bar", edits=bar_edits)
        if is_safe_fix(score=sheet_on_score.score, fix=bar_fix, measure_id=measure_id):
            edits.extend(bar_edits)
            place_count += len(fixes)
    if not edits:
        return None
    return SuggestedFix(
        description=f"Take the sheet's reading in {place_count} places", edits=tuple(edits)
    )
