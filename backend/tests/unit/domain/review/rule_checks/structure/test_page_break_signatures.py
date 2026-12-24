from dataclasses import replace

from app.domain.review.model.edits import (
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.review.model.issues import (
    IssueLevel,
    SuggestedFix,
)
from app.domain.review.rule_checks.structure.page_break_signatures import (
    check_page_break_signatures,
    clef_finding_key,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    TREBLE_ON_STAFF_1,
    context_of,
    context_with_failed_pages,
    full_measure,
    measure_on_page,
    quarter_note,
    score_of,
)

TWO_SHARPS = KeySignature(fifths=2)
ONE_FLAT = KeySignature(fifths=-1)
BASS_ON_STAFF_1 = StaffClef(staff_number=1, clef=Clef.BASS)
BASS_ON_STAFF_2 = StaffClef(staff_number=2, clef=Clef.BASS)
TENOR_ON_STAFF_2 = StaffClef(staff_number=2, clef=Clef.TENOR)
FIRST_MEASURE_OF_PAGE_2 = ElementId("P1-pg1-m2")


def _first_measure_in_two_sharps() -> Measure:
    return replace(full_measure(0), printed_key_signature=TWO_SHARPS)


def _page_start(*, page_number: int = 2, printed_key: KeySignature | None = None) -> Measure:
    measure = replace(full_measure(1), printed_key_signature=printed_key)
    return measure_on_page(measure=measure, page_number=page_number)


def test_page_repeating_the_key_and_clef_in_force_has_no_issues() -> None:
    page_start = replace(_page_start(printed_key=TWO_SHARPS), printed_clefs=(TREBLE_ON_STAFF_1,))
    context = context_of(score_of(_first_measure_in_two_sharps(), page_start))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_page_starting_in_another_key_is_reported_with_fix_keeping_the_earlier_key() -> None:
    page_start = _page_start(printed_key=ONE_FLAT)
    context = context_of(score_of(_first_measure_in_two_sharps(), page_start))

    issues = check_page_break_signatures(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "page_break_signatures:P1-pg1-m2:key"
    assert only_issue.level == IssueLevel.PART
    assert only_issue.target_id == FIRST_MEASURE_OF_PAGE_2
    assert only_issue.page_number == 2
    assert only_issue.message == (
        "Page 2 starts with a key signature of 1 flat, but page 1 ended with 2 sharps."
    )
    assert only_issue.suggested_action == SuggestedFix(
        description="Remove the printed key signature, keep 2 sharps",
        edits=(SetPrintedKeySignature(element_id=FIRST_MEASURE_OF_PAGE_2, key_signature=None),),
    )


def test_first_key_printed_at_a_page_start_is_not_a_conflict() -> None:
    page_start = _page_start(printed_key=ONE_FLAT)
    context = context_of(score_of(full_measure(0), page_start))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_key_change_inside_a_page_is_not_checked() -> None:
    key_change_on_page_1 = replace(full_measure(1), printed_key_signature=ONE_FLAT)
    context = context_of(score_of(_first_measure_in_two_sharps(), key_change_on_page_1))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_time_signature_change_at_a_page_start_is_not_flagged() -> None:
    three_four = TimeSignature(beats=3, beat_unit=4)
    page_start = replace(_page_start(), printed_time_signature=three_four)
    context = context_of(score_of(full_measure(0), page_start))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_page_starting_with_another_clef_is_reported_with_fix_keeping_the_earlier_clef() -> None:
    page_start = replace(_page_start(), printed_clefs=(BASS_ON_STAFF_1,))
    context = context_of(score_of(full_measure(0), page_start))

    issues = check_page_break_signatures(context)

    only_issue = issues[0]
    assert only_issue.issue_id == "page_break_signatures:P1-pg1-m2:clef"
    assert only_issue.message == (
        "Page 2 starts with a bass clef, but page 1 ended with a treble clef."
    )
    assert only_issue.suggested_action == SuggestedFix(
        description="Remove the printed clef, keep the treble clef",
        edits=(SetPrintedClef(element_id=FIRST_MEASURE_OF_PAGE_2, staff_number=1, clef=None),),
    )


def test_clef_conflict_on_a_second_staff_names_the_staff() -> None:
    voice_on_staff_2 = Voice(
        voice_number=2, staff_number=2, events=(quarter_note("P1-pg1-m1-v2-e1"),)
    )
    first_measure = full_measure(0)
    two_staff_first_measure = replace(
        first_measure,
        printed_clefs=(TREBLE_ON_STAFF_1, BASS_ON_STAFF_2),
        voices=(*first_measure.voices, voice_on_staff_2),
    )
    page_start = replace(_page_start(), printed_clefs=(TENOR_ON_STAFF_2,))
    context = context_of(score_of(two_staff_first_measure, page_start))

    issues = check_page_break_signatures(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "page_break_signatures:P1-pg1-m2:clef-staff2"
    assert only_issue.suggested_action == SuggestedFix(
        description="Remove the printed clef, keep the bass clef",
        edits=(SetPrintedClef(element_id=FIRST_MEASURE_OF_PAGE_2, staff_number=2, clef=None),),
    )


def test_first_clef_printed_at_a_page_start_is_not_a_conflict() -> None:
    page_start = replace(_page_start(), printed_clefs=(TREBLE_ON_STAFF_1, TENOR_ON_STAFF_2))
    context = context_of(score_of(full_measure(0), page_start))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_page_break_next_to_a_failed_page_is_not_checked() -> None:
    page_start = _page_start(page_number=3, printed_key=ONE_FLAT)
    score = score_of(_first_measure_in_two_sharps(), page_start)
    context = context_with_failed_pages(score=score, failed_page_numbers=frozenset({2}))

    issues = check_page_break_signatures(context)

    assert issues == ()


def test_clef_finding_key_names_staves_after_the_first() -> None:
    assert clef_finding_key(1) == "clef"
    assert clef_finding_key(2) == "clef-staff2"
