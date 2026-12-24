"""The review layer that turns differences between score and part sheets into issues.

The score's reading stays unless the user takes the sheet's: a suggested fix holds a copy of
what the sheet says, so it still applies after the sheet is read again or removed.
"""

from dataclasses import dataclass
from itertools import count, groupby
from typing import assert_never

from app.domain.part_sheets.comparison import (
    PartComparison,
    source_disagreements_from_scores,
)
from app.domain.part_sheets.disagreements import (
    DisagreementKind,
    SourceDisagreement,
)
from app.domain.part_sheets.fix_safety import (
    is_safe_fix,
)
from app.domain.part_sheets.line_grouping import (
    LINE_FINDING_KEY,
    NoteDifference,
    SheetOnScore,
    grouped_by_line,
)
from app.domain.part_sheets.words import (
    WordDifference,
    score_with_words_from_sheets,
    word_differences,
)
from app.domain.review.model.edits import (
    InsertEvent,
    RemoveEvent,
    ReplaceEvent,
)
from app.domain.review.model.issue_id import (
    IssueId,
    issue_id_for_element,
    parts_of_issue_id,
)
from app.domain.review.model.issues import (
    IssueLevel,
    PartSheetPlace,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.review.rule_checks.basics.descriptions import (
    describe_reading,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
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
    Part,
    Score,
)
from app.domain.score.views.timed_events import (
    timed_events,
)

NOTE_CHECK_NAME = "part_sheet_note"
WORDS_CHECK_NAME = "part_sheet_words"
BAR_CHECK_NAME = "part_sheet_bar"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmedPartSheet:
    """A read part sheet the user matched to a part.

    Attributes:
        source_number: The sheet's number within the job.
        name: What to call the sheet in messages: its file name.
        part_id: The part of the score it is.
        sheet_score: What was read from it.
    """

    source_number: int
    name: str
    part_id: ElementId
    sheet_score: Score


@dataclass(frozen=True, slots=True, kw_only=True)
class _Place:
    """Where to show an issue."""

    page_number: int
    position: ScorePosition


def score_with_sheet_words(*, score: Score, sheets: tuple[ConfirmedPartSheet, ...]) -> Score:
    """The score with the sheets' words in every bar that has none of its own."""
    if not sheets:
        return score
    comparisons = tuple(_comparison_of_sheet(score=score, sheet=sheet) for sheet in sheets)
    return score_with_words_from_sheets(comparisons=comparisons)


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
    differences = _differences_of_sheet(score=score, sheet=sheet)
    decided_subjects = {parts_of_issue_id(issue_id).subject for issue_id in decided_issue_ids}
    decided_line_measure_ids = _measure_ids_of_decided_lines(
        score=score, sheet=sheet, decided_issue_ids=decided_issue_ids
    )
    return tuple(
        difference.issue
        for difference in differences
        if _is_replaceable(difference.issue)
        and difference.issue.issue_id not in decided_issue_ids
        and difference.issue.target_id not in decided_subjects
        and difference.measure_id not in decided_line_measure_ids
    )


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
    line_key_start = f"s{sheet.source_number}-{LINE_FINDING_KEY}"
    decided_measure_ids = {
        parts.subject
        for parts in map(parts_of_issue_id, decided_issue_ids)
        if parts.finding_key.startswith(line_key_start)
    }
    return frozenset(
        measure.element_id
        for part in score.parts
        if part.element_id == sheet.part_id
        for line in _line_measures(part)
        if any(measure.element_id in decided_measure_ids for measure in line)
        for measure in line
    )


def _line_measures(part: Part) -> list[tuple[Measure, ...]]:
    lines = groupby(
        part.measures,
        key=lambda measure: (measure.provenance.page_number, measure.provenance.system_number),
    )
    return [tuple(measures) for _, measures in lines]


def _differences_of_sheet(*, score: Score, sheet: ConfirmedPartSheet) -> list[NoteDifference]:
    """Every difference in notes and bars, with the score bar it is in."""
    disagreements = source_disagreements_from_scores(_comparison_of_sheet(score=score, sheet=sheet))
    builder = _IssueBuilder(score=score, sheet=sheet)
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
    builder = _IssueBuilder(score=score, sheet=sheet)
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


class _IssueBuilder:
    def __init__(self, *, score: Score, sheet: ConfirmedPartSheet) -> None:
        self._score = score
        self._sheet = sheet
        self._places = _places(score=score, part_id=sheet.part_id)
        self._used_ids = _element_ids_of_part(score=score, part_id=sheet.part_id)

    def issue(self, run: tuple[SourceDisagreement, ...]) -> ReviewIssue:
        """The issue of one difference, or of notes missed in a row."""
        first = run[0]
        match first.kind:
            case DisagreementKind.DIFFERENT_EVENT:
                return self._different_event(first)
            case DisagreementKind.EVENT_MISSING_IN_SHEET:
                return self._note_too_many(first)
            case DisagreementKind.EVENT_MISSING_IN_SCORE:
                return self._missed_notes(run)
            case DisagreementKind.MEASURE_MISSING_IN_SCORE:
                message = f"Part sheet '{self._sheet.name}' has one or more bars after this one."
                return self._bar_issue(disagreement=first, message=message)
            case DisagreementKind.MEASURE_MISSING_AT_START:
                message = f"Part sheet '{self._sheet.name}' has one or more bars before this one."
                return self._bar_issue(disagreement=first, message=message)
            case DisagreementKind.MEASURE_MISSING_IN_SHEET:
                message = f"Part sheet '{self._sheet.name}' lacks this bar or some bars from here."
                return self._bar_issue(disagreement=first, message=message)
            case _:
                assert_never(first.kind)

    def words_issue(self, difference: WordDifference) -> ReviewIssue:
        """The issue of a bar whose words differ."""
        target_id = difference.bar.measure_id
        place = self._places[target_id]
        message = (
            f"Part sheet '{self._sheet.name}' sings '{difference.sheet_text}' here, "
            f"the score '{difference.score_text}'."
        )
        fix = None
        if difference.edits:
            fix = SuggestedFix(
                description=f"Take the words '{difference.sheet_text}'", edits=difference.edits
            )
        return ReviewIssue(
            issue_id=issue_id_for_element(
                check_name=WORDS_CHECK_NAME,
                target_id=target_id,
                finding_key=f"s{self._sheet.source_number}",
            ),
            check_name=WORDS_CHECK_NAME,
            level=IssueLevel.MEASURE,
            target_id=target_id,
            page_number=place.page_number,
            position=place.position,
            message=message,
            suggested_action=fix,
            part_sheet_place=PartSheetPlace(
                source_number=self._sheet.source_number,
                file_name=self._sheet.name,
                page_number=difference.bar.sheet_provenance.page_number,
                bounding_box=difference.bar.sheet_provenance.bounding_box,
            ),
        )

    def _different_event(self, disagreement: SourceDisagreement) -> ReviewIssue:
        reading = disagreement.sheet_reading
        fix = None
        message = f"Part sheet '{self._sheet.name}' says something else here."
        if reading is not None:
            described = describe_reading(reading)
            message = f"Part sheet '{self._sheet.name}' has {described} here."
            edit = ReplaceEvent(element_id=disagreement.score_element_id, replacement=reading)
            fix = SuggestedFix(description=f"Change to {described}", edits=(edit,))
        return self._note_issue(disagreement=disagreement, message=message, fix=fix)

    def _note_too_many(self, disagreement: SourceDisagreement) -> ReviewIssue:
        fix = None
        if disagreement.score_reading is not None:
            edit = RemoveEvent(element_id=disagreement.score_element_id)
            described = describe_reading(disagreement.score_reading)
            fix = SuggestedFix(description=f"Remove the {described}", edits=(edit,))
        message = f"Part sheet '{self._sheet.name}' does not have this."
        return self._note_issue(disagreement=disagreement, message=message, fix=fix)

    def _missed_notes(self, run: tuple[SourceDisagreement, ...]) -> ReviewIssue:
        first = run[0]
        readings = [item.sheet_reading for item in run if item.sheet_reading is not None]
        described = ", ".join(describe_reading(reading) for reading in readings)
        fix = None
        message = f"Part sheet '{self._sheet.name}' has more notes here."
        if len(readings) == len(run):
            message = f"Part sheet '{self._sheet.name}' also has {described} here."
            fix = SuggestedFix(description=f"Add {described}", edits=self._insert_edits(run))
        target_id = first.previous_element_id or first.measure_id
        level = IssueLevel.MEASURE if first.previous_element_id is None else IssueLevel.ELEMENT
        place = self._places[target_id]
        fix = self._only_if_safe(fix=fix, measure_id=first.measure_id)
        return ReviewIssue(
            issue_id=issue_id_for_element(
                check_name=NOTE_CHECK_NAME,
                target_id=target_id,
                finding_key=f"s{first.sheet_source_number}-missing",
            ),
            check_name=NOTE_CHECK_NAME,
            level=level,
            target_id=target_id,
            page_number=place.page_number,
            position=place.position,
            message=message,
            suggested_action=fix,
            part_sheet_place=self._sheet_place(first),
        )

    def _sheet_place(self, disagreement: SourceDisagreement) -> PartSheetPlace | None:
        provenance = disagreement.sheet_provenance
        if provenance is None:
            return None
        return PartSheetPlace(
            source_number=disagreement.sheet_source_number,
            file_name=self._sheet.name,
            page_number=provenance.page_number,
            bounding_box=provenance.bounding_box,
        )

    def _only_if_safe(
        self, *, fix: SuggestedFix | None, measure_id: ElementId
    ) -> SuggestedFix | None:
        if fix is None or not is_safe_fix(score=self._score, fix=fix, measure_id=measure_id):
            return None
        return fix

    def _insert_edits(self, run: tuple[SourceDisagreement, ...]) -> tuple[InsertEvent, ...]:
        edits: list[InsertEvent] = []
        previous_element_id = run[0].previous_element_id
        for disagreement in run:
            if disagreement.sheet_reading is None:
                continue
            event_id = self._unused_event_id(disagreement)
            edits.append(
                InsertEvent(
                    element_id=disagreement.measure_id,
                    voice_number=disagreement.voice_number,
                    event_id=event_id,
                    previous_element_id=previous_element_id,
                    content=disagreement.sheet_reading,
                )
            )
            previous_element_id = event_id
        return tuple(edits)

    def _unused_event_id(self, disagreement: SourceDisagreement) -> ElementId:
        stem = (
            f"{disagreement.measure_id}-v{disagreement.voice_number}"
            f"-s{disagreement.sheet_source_number}x"
        )
        candidate = next(
            candidate
            for candidate in (element_id_from_text(f"{stem}{number}") for number in count(1))
            if candidate not in self._used_ids
        )
        self._used_ids.add(candidate)
        return candidate

    def _note_issue(
        self, *, disagreement: SourceDisagreement, message: str, fix: SuggestedFix | None
    ) -> ReviewIssue:
        target_id = disagreement.score_element_id
        place = self._places[target_id]
        fix = self._only_if_safe(fix=fix, measure_id=disagreement.measure_id)
        return ReviewIssue(
            issue_id=issue_id_for_element(
                check_name=NOTE_CHECK_NAME,
                target_id=target_id,
                finding_key=f"s{disagreement.sheet_source_number}",
            ),
            check_name=NOTE_CHECK_NAME,
            level=IssueLevel.ELEMENT,
            target_id=target_id,
            page_number=place.page_number,
            position=place.position,
            message=message,
            suggested_action=fix,
            part_sheet_place=self._sheet_place(disagreement),
        )

    def _bar_issue(self, *, disagreement: SourceDisagreement, message: str) -> ReviewIssue:
        target_id = disagreement.score_element_id
        place = self._places[target_id]
        return ReviewIssue(
            issue_id=issue_id_for_element(
                check_name=BAR_CHECK_NAME,
                target_id=target_id,
                finding_key=f"s{disagreement.sheet_source_number}-{_bar_key(disagreement.kind)}",
            ),
            check_name=BAR_CHECK_NAME,
            level=IssueLevel.MEASURE,
            target_id=target_id,
            page_number=place.page_number,
            position=place.position,
            message=message,
            part_sheet_place=self._sheet_place(disagreement),
        )


def _bar_key(kind: DisagreementKind) -> str:
    """Tells the bar findings of one bar apart."""
    if kind is DisagreementKind.MEASURE_MISSING_AT_START:
        return "before"
    if kind is DisagreementKind.MEASURE_MISSING_IN_SCORE:
        return "after"
    return "here"


def _places(*, score: Score, part_id: ElementId) -> dict[ElementId, _Place]:
    """Where each measure, note and rest of the part is."""
    places: dict[ElementId, _Place] = {}
    for part in score.parts:
        if part.element_id != part_id:
            continue
        for measure in part.measures:
            places[measure.element_id] = _Place(
                page_number=measure.provenance.page_number,
                position=ScorePosition(measure_index=measure.index, offset=MEASURE_START),
            )
        for voice_line in timed_events(part):
            for timed_measure in voice_line.measures:
                for timed_event in timed_measure.events:
                    for element in notes_and_rests_of_event(timed_event.event):
                        places[element.element_id] = _Place(
                            page_number=element.provenance.page_number,
                            position=timed_event.position,
                        )
    return places


def _element_ids_of_part(*, score: Score, part_id: ElementId) -> set[ElementId]:
    """Every note and rest id of the part, also of voices as read before a correction."""
    return {
        element.element_id
        for part in score.parts
        if part.element_id == part_id
        for measure in part.measures
        for voice in measure.voices
        for event in (*voice.events, *(voice.events_as_read or ()))
        for element in notes_and_rests_of_event(event)
    }
