"""The review layer that turns differences between score and part sheets into issues.

The score's reading stays unless the user takes the sheet's: a suggested fix holds a copy of
what the sheet says, so it still applies after the sheet is read again or removed.
"""

from itertools import groupby

from app.domain.part_sheets.comparing.bar_alignment import PartComparison
from app.domain.part_sheets.comparing.comparison import source_disagreements_from_scores
from app.domain.part_sheets.comparing.disagreements import DisagreementKind, SourceDisagreement
from app.domain.part_sheets.reviewing.issue_builder import (
    NOTE_CHECK_NAME,
    ConfirmedPartSheet,
    IssueBuilder,
)
from app.domain.part_sheets.reviewing.line_grouping import (
    LINE_FINDING_KEY,
    NoteDifference,
    SheetOnScore,
    grouped_by_line,
)
from app.domain.part_sheets.reviewing.words import (
    fill_words_from_sheets,
    score_with_words_from_sheets,
    word_differences,
)
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_score, parts_of_issue_id
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score


def score_with_sheet_words(*, score: Score, sheets: tuple[ConfirmedPartSheet, ...]) -> Score:
    """The score with the sheets' words in every bar that has none of its own."""
    comparisons = tuple(_comparison_of_sheet(score=score, sheet=sheet) for sheet in sheets)
    return score_with_words_from_sheets(score=score, comparisons=comparisons)


FILLED_WORDS_CHECK_NAME = "part_sheet_words_filled"


def filled_words_issues(
    *, score: Score, sheets: tuple[ConfirmedPartSheet, ...]
) -> tuple[ReviewIssue, ...]:
    """One settled entry per sheet whose words fill bars, so the user sees where they are from."""
    comparisons = tuple(_comparison_of_sheet(score=score, sheet=sheet) for sheet in sheets)
    fill = fill_words_from_sheets(score=score, comparisons=comparisons)
    issues: list[ReviewIssue] = []
    for sheet in sheets:
        bar_ids = fill.bar_ids_by_sheet.get(sheet.source_number)
        if bar_ids is not None:
            issues.append(_filled_words_issue(score=score, sheet=sheet, bar_ids=bar_ids))
    return tuple(issues)


def _filled_words_issue(
    *, score: Score, sheet: ConfirmedPartSheet, bar_ids: tuple[ElementId, ...]
) -> ReviewIssue:
    measures_by_id = {
        measure.element_id: measure for part in score.parts for measure in part.measures
    }
    filled_measures = [measures_by_id[bar_id] for bar_id in bar_ids]
    first_measure = filled_measures[0]
    bar_numbers = ", ".join(str(measure.index + 1) for measure in filled_measures)
    bars = "bar" if len(filled_measures) == 1 else "bars"
    return ReviewIssue(
        issue_id=issue_id_for_score(
            check_name=FILLED_WORDS_CHECK_NAME, finding_key=f"s{sheet.source_number}"
        ),
        check_name=FILLED_WORDS_CHECK_NAME,
        level=IssueLevel.SCORE,
        page_number=first_measure.provenance.page_number,
        position=ScorePosition(measure_index=first_measure.index, offset=MEASURE_START),
        message=f"Words of {bars} {bar_numbers} come from part sheet '{sheet.name}'.",
        is_settled=True,
    )


class PartSheetComparisonLayer:
    """Raises an issue wherever a part sheet and the score differ."""

    def __init__(
        self,
        *,
        sheets: tuple[ConfirmedPartSheet, ...],
        judged_issue_ids: frozenset[IssueId] = frozenset(),
    ) -> None:
        """Compare with these sheets.

        A difference the AI already judged stays on its own: grouped into a line, its answer
        would be lost.
        """
        self._sheets = sheets
        self._judged_issue_ids = judged_issue_ids

    @property
    def name(self) -> str:
        """The layer's name."""
        return "part_sheets"

    async def run(self, score: Score) -> tuple[ReviewIssue, ...]:
        """The issues of every sheet, in no particular order."""
        return self.find_issues(score)

    def find_issues(self, score: Score) -> tuple[ReviewIssue, ...]:
        """As `run`; comparing long pieces takes a while, so call it in a worker thread."""
        return tuple(
            issue
            for sheet in self._sheets
            for issue in _issues_of_sheet(
                score=score, sheet=sheet, judged_issue_ids=self._judged_issue_ids
            )
        )


def _comparison_of_sheet(*, score: Score, sheet: ConfirmedPartSheet) -> PartComparison:
    return PartComparison(
        score=score,
        part_id=sheet.part_id,
        sheet_score=sheet.sheet_score,
        sheet_source_number=sheet.source_number,
    )


def differences_to_judge(
    *, score: Score, sheet: ConfirmedPartSheet, decided_issue_ids: frozenset[IssueId]
) -> tuple[ReviewIssue, ...]:
    """The notes and rests the sheet reads differently and the user has not decided on.

    Only differences with a note or rest on both sides, whose reading can be taken in place:
    those the AI can fully answer. One issue each, never grouped into lines. A decision about
    a note, or about a whole line of this sheet, leaves it with the user.
    """
    decided_subjects = {parts_of_issue_id(issue_id).subject for issue_id in decided_issue_ids}
    decided_line_measure_ids = _measure_ids_of_decided_lines(
        score=score, sheet=sheet, decided_issue_ids=decided_issue_ids
    )
    open_issues: list[ReviewIssue] = []
    for difference in _differences_of_sheet(score=score, sheet=sheet):
        issue = difference.issue
        is_note_decided = issue.issue_id in decided_issue_ids or issue.target_id in decided_subjects
        is_line_decided = difference.measure_id in decided_line_measure_ids
        is_left_to_the_user = is_note_decided or is_line_decided
        if _is_replaceable(issue) and not is_left_to_the_user:
            open_issues.append(issue)
    return tuple(open_issues)


def _is_replaceable(issue: ReviewIssue) -> bool:
    fix = issue.suggested_action
    return (
        issue.check_name == NOTE_CHECK_NAME
        and isinstance(fix, SuggestedFix)
        and all(isinstance(edit, ReplaceEvent) for edit in fix.edits)
    )


def _measure_ids_of_decided_lines(
    *, score: Score, sheet: ConfirmedPartSheet, decided_issue_ids: frozenset[IssueId]
) -> frozenset[ElementId]:
    """The bars on every line of the sheet's part that the user decided on as a whole."""
    decided_measure_ids = _measure_ids_of_line_decisions(
        sheet=sheet, decided_issue_ids=decided_issue_ids
    )
    ids_on_decided_lines: set[ElementId] = set()
    for line in _lines_of_part(score=score, part_id=sheet.part_id):
        line_ids = {measure.element_id for measure in line}
        is_line_decided = bool(line_ids & decided_measure_ids)
        if is_line_decided:
            ids_on_decided_lines.update(line_ids)
    return frozenset(ids_on_decided_lines)


def _measure_ids_of_line_decisions(
    *, sheet: ConfirmedPartSheet, decided_issue_ids: frozenset[IssueId]
) -> set[str]:
    """The bar each decision about a whole line of this sheet was made at."""
    line_key_start = f"s{sheet.source_number}-{LINE_FINDING_KEY}"
    decided = [parts_of_issue_id(issue_id) for issue_id in decided_issue_ids]
    return {parts.subject for parts in decided if parts.finding_key.startswith(line_key_start)}


def _lines_of_part(*, score: Score, part_id: ElementId) -> list[tuple[Measure, ...]]:
    lines: list[tuple[Measure, ...]] = []
    for part in score.parts:
        if part.element_id == part_id:
            lines.extend(_line_measures(part))
    return lines


def _line_measures(part: Part) -> list[tuple[Measure, ...]]:
    lines = groupby(
        part.measures,
        key=lambda measure: (measure.provenance.page_number, measure.provenance.system_number),
    )
    return [tuple(measures) for _, measures in lines]


def _differences_of_sheet(*, score: Score, sheet: ConfirmedPartSheet) -> list[NoteDifference]:
    """Every difference in notes and bars, with the score bar it is in."""
    disagreements = source_disagreements_from_scores(_comparison_of_sheet(score=score, sheet=sheet))
    builder = IssueBuilder(score=score, sheet=sheet)
    differences: list[NoteDifference] = []
    # Several notes missed in a row are one issue, so they are inserted in their order.
    for _, run in groupby(disagreements, key=_run_key):
        first, *others = run
        issue = builder.issue((first, *others))
        differences.append(NoteDifference(issue=issue, measure_id=first.measure_id))
    return differences


def _issues_of_sheet(
    *, score: Score, sheet: ConfirmedPartSheet, judged_issue_ids: frozenset[IssueId]
) -> list[ReviewIssue]:
    comparison = _comparison_of_sheet(score=score, sheet=sheet)
    builder = IssueBuilder(score=score, sheet=sheet)
    differences: list[NoteDifference] = []
    issues: list[ReviewIssue] = []
    for difference in _differences_of_sheet(score=score, sheet=sheet):
        issue = difference.issue
        if issue.check_name == NOTE_CHECK_NAME and issue.issue_id not in judged_issue_ids:
            differences.append(difference)
        else:
            issues.append(issue)
    sheet_on_score = SheetOnScore(
        score=score, part_id=sheet.part_id, source_number=sheet.source_number, name=sheet.name
    )
    issues.extend(grouped_by_line(differences=differences, sheet_on_score=sheet_on_score))
    issues.extend(builder.words_issue(difference) for difference in word_differences(comparison))
    return issues


def _run_key(disagreement: SourceDisagreement) -> tuple[object, ...]:
    if disagreement.kind is DisagreementKind.EVENT_MISSING_IN_SCORE:
        return (disagreement.kind, disagreement.measure_id, disagreement.previous_element_id)
    return (disagreement.kind, disagreement.score_element_id, disagreement.sheet_element_id)
