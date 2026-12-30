"""Check: a page must not start in a different key or clef than the previous page ended in.

Handwritten sheets repeat the key and clef at the start of every page. A repeat that differs
from what was in force is usually a misreading, so the fix removes the printed sign and the
earlier one stays in force. A time signature at a page start is a real change and not checked.
"""

from dataclasses import dataclass
from itertools import pairwise

from app.domain.review.model.edits.bar_edit_types import SetPrintedClef, SetPrintedKeySignature
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import describe_clef, describe_key_signature
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, StaffClef
from app.domain.score.model.measure import Measure
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    signatures_after_measure,
)

PAGE_BREAK_SIGNATURES_CHECK_NAME = "page_break_signatures"
KEY_FINDING_KEY = "key"
CLEF_FINDING_KEY = "clef"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageBreak:
    """The first measure of a page and the signs in force at the end of the previous page.

    Attributes:
        first_measure: The first measure of the new page.
        signatures_before: The signs in force at the last measure of the previous page.
        previous_page_number: The page the previous measure was read from.
    """

    first_measure: Measure
    signatures_before: EffectiveSignatures
    previous_page_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _ConflictToReport:
    """A sign at a page start that differs from the one in force, ready to become an issue.

    Attributes:
        page_break: Where the conflict is.
        finding_key: `key`, or the clef key of the staff.
        message: What differs, for the user.
        fix: The fix that removes the printed sign.
    """

    page_break: PageBreak
    finding_key: str
    message: str
    fix: SuggestedFix


def check_page_break_signatures(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find pages that start with a key or clef different from the one in force before.

    Nothing is reported where nothing was in force before (a first key printed on page 2), and
    page breaks next to a failed page are skipped, because the missing page may have changed
    the sign.

    Args:
        context: The score, settings and views to check.

    Returns:
        Part issues on the first measure of the page, with finding key `key`, `clef` (staff 1)
        or `clef-staffN` (other staves).
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        for page_break in _page_breaks_without_gap(context=context, part_views=part_views):
            conflicts = _key_conflicts(page_break) + _clef_conflicts(page_break)
            issues.extend(_conflict_issue(conflict) for conflict in conflicts)
    return tuple(issues)


def _page_breaks_without_gap(*, context: CheckContext, part_views: PartViews) -> list[PageBreak]:
    """A page break next to a failed page is not checked: that page may have changed the signs."""
    page_breaks: list[PageBreak] = []
    for page_break in page_breaks_of_part(part_views):
        has_gap = context.has_failed_page_between(
            earlier_page_number=page_break.previous_page_number,
            later_page_number=page_break.first_measure.provenance.page_number,
        )
        if not has_gap:
            page_breaks.append(page_break)
    return page_breaks


def page_breaks_of_part(part_views: PartViews) -> list[PageBreak]:
    """The first measure of each page of the part, with the signs in force before it."""
    measures = part_views.part.measures
    page_breaks: list[PageBreak] = []
    for previous_measure, measure in pairwise(measures):
        previous_page_number = previous_measure.provenance.page_number
        is_new_page = measure.provenance.page_number != previous_page_number
        if is_new_page:
            signatures_before = signatures_after_measure(
                signatures=part_views.signatures_per_measure[previous_measure.index],
                measure=previous_measure,
            )
            page_break = PageBreak(
                first_measure=measure,
                signatures_before=signatures_before,
                previous_page_number=previous_page_number,
            )
            page_breaks.append(page_break)
    return page_breaks


def _key_conflicts(page_break: PageBreak) -> list[_ConflictToReport]:
    printed_key = page_break.first_measure.printed_key_signature
    key_before = page_break.signatures_before.key_signature
    if printed_key is None or key_before is None:
        return []
    if printed_key == key_before:
        return []
    page_number = page_break.first_measure.provenance.page_number
    message = (
        f"Page {page_number} starts with a key signature of {describe_key_signature(printed_key)}, "
        f"but page {page_break.previous_page_number} ended with "
        f"{describe_key_signature(key_before)}."
    )
    remove_key = SetPrintedKeySignature(
        element_id=page_break.first_measure.element_id, key_signature=None
    )
    fix = SuggestedFix(
        description=f"Remove the printed key signature, keep {describe_key_signature(key_before)}",
        edits=(remove_key,),
    )
    conflict = _ConflictToReport(
        page_break=page_break, finding_key=KEY_FINDING_KEY, message=message, fix=fix
    )
    return [conflict]


def _clef_conflicts(page_break: PageBreak) -> list[_ConflictToReport]:
    conflicts: list[_ConflictToReport] = []
    for printed_clef in page_break.first_measure.printed_clefs:
        conflict = _clef_conflict_on_staff(page_break=page_break, printed_clef=printed_clef)
        if conflict is not None:
            conflicts.append(conflict)
    return conflicts


def _clef_conflict_on_staff(
    *, page_break: PageBreak, printed_clef: StaffClef
) -> _ConflictToReport | None:
    staff_number = printed_clef.staff_number
    clef_before = page_break.signatures_before.clef_on_staff(staff_number)
    if clef_before is None:
        return None
    if clef_before == printed_clef.clef:
        return None
    page_number = page_break.first_measure.provenance.page_number
    message = (
        f"Page {page_number} starts with a {describe_clef(printed_clef.clef)}, but page "
        f"{page_break.previous_page_number} ended with a {describe_clef(clef_before)}."
    )
    remove_clef = SetPrintedClef(
        element_id=page_break.first_measure.element_id, staff_number=staff_number, clef=None
    )
    fix = SuggestedFix(
        description=f"Remove the printed clef, keep the {describe_clef(clef_before)}",
        edits=(remove_clef,),
    )
    return _ConflictToReport(
        page_break=page_break,
        finding_key=clef_finding_key(staff_number),
        message=message,
        fix=fix,
    )


def clef_finding_key(staff_number: int) -> str:
    """Return the finding key of a clef conflict, unique per staff.

    Args:
        staff_number: The staff, counted from 1.

    Returns:
        `clef` for the first staff, `clef-staff2` and so on for the others, so ids of
        single-staff parts stay short.
    """
    if staff_number == FIRST_STAFF_NUMBER:
        return CLEF_FINDING_KEY
    return f"{CLEF_FINDING_KEY}-staff{staff_number}"


def _conflict_issue(conflict: _ConflictToReport) -> ReviewIssue:
    first_measure = conflict.page_break.first_measure
    issue_id = issue_id_for_element(
        check_name=PAGE_BREAK_SIGNATURES_CHECK_NAME,
        target_id=first_measure.element_id,
        finding_key=conflict.finding_key,
    )
    measure_start = ScorePosition(measure_index=first_measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=PAGE_BREAK_SIGNATURES_CHECK_NAME,
        level=IssueLevel.PART,
        target_id=first_measure.element_id,
        page_number=first_measure.provenance.page_number,
        position=measure_start,
        message=conflict.message,
        suggested_action=conflict.fix,
    )
