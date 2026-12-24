from dataclasses import replace

import pytest

from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issue_order import open_issues_in_review_order
from app.domain.review.model.issues import ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, NoteReading, Provenance
from app.domain.score.basics.signatures import Clef, KeySignature, StaffClef
from app.domain.score.model.events import Note
from app.domain.score.model.score import Score
from app.imaging.notes.note_head_check import (
    NOTE_HEAD_CHECK_NAME,
    NoteHeadCheckSettings,
    NoteHeadPositionLayer,
)
from app.imaging.notes.note_heads import PixelBox
from app.imaging.pixels.page_analysis import AnalyzedPage
from app.imaging.pixels.staff_lines import find_staves
from tests.unit.domain.review.rule_checks.score_builders import (
    measure_with_events,
    score_of,
)
from tests.unit.domain.sample_elements import QUARTER
from tests.unit.imaging.synthetic_pages import (
    PEN,
    DrawnNote,
    DrawnStaff,
    blank_page,
    draw_note,
    draw_staff,
    ink_of,
)

SETTINGS = NoteHeadCheckSettings(unclear_distance=0.4, wrong_position_distance=0.75)
STAFF = DrawnStaff(top_line_y=200)
NOTE_ID = "P1-pg1-m1-v1-e1"
D4 = Pitch(step=Step.D, alteration=0, octave=4)
E4 = Pitch(step=Step.E, alteration=0, octave=4)
F4 = Pitch(step=Step.F, alteration=0, octave=4)


def page_with_one_note(*, position: float) -> tuple[AnalyzedPage, PixelBox]:
    """A page with one hollow note head at a staff position."""
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    box = draw_note(
        page=page, staff=STAFF, note=DrawnNote(x=500, position=position, is_hollow=True)
    )
    ink = ink_of(page)
    return AnalyzedPage(ink=ink, staves=find_staves(ink)), box


def relative_box(*, box: PixelBox, page: AnalyzedPage) -> BoundingBox:
    page_height, page_width = page.ink.shape
    return BoundingBox(
        x0=box.left / page_width,
        y0=box.top / page_height,
        x1=box.right / page_width,
        y1=box.bottom / page_height,
    )


def score_with_one_note(
    *, pitch: Pitch, bounding_box: BoundingBox, key_signature: KeySignature | None = None
) -> Score:
    note = Note(
        element_id=element_id_from_text(NOTE_ID),
        pitch=pitch,
        duration=QUARTER,
        provenance=Provenance(page_number=1, bounding_box=bounding_box, confidence=0.9),
    )
    measure = replace(
        measure_with_events(index=0, events=(note,)), printed_key_signature=key_signature
    )
    return score_of(measure)


def issues_for(*, pitch: Pitch, head_position: float) -> tuple[ReviewIssue, ...]:
    page, box = page_with_one_note(position=head_position)
    score = score_with_one_note(pitch=pitch, bounding_box=relative_box(box=box, page=page))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})
    return layer.issues_of_score(score)


def suggested_pitch(issue: ReviewIssue) -> Pitch:
    fix = issue.suggested_action
    assert isinstance(fix, SuggestedFix)
    (edit,) = fix.edits
    assert isinstance(edit, ReplaceEvent)
    assert isinstance(edit.replacement, NoteReading)
    return edit.replacement.pitch


def test_note_whose_head_fits_its_pitch_is_not_flagged() -> None:
    assert issues_for(pitch=E4, head_position=0) == ()


def test_head_on_another_line_is_flagged_with_the_measured_pitch() -> None:
    (issue,) = issues_for(pitch=D4, head_position=0)

    assert issue.check_name == NOTE_HEAD_CHECK_NAME
    assert str(issue.target_id) == NOTE_ID
    assert issue.page_number == 1
    assert "sits where E4 is written" in issue.message
    assert suggested_pitch(issue) == E4


def test_head_between_two_positions_suggests_the_neighbour() -> None:
    (issue,) = issues_for(pitch=D4, head_position=-0.5)

    assert "between two lines or spaces" in issue.message
    assert suggested_pitch(issue) == E4


def test_clef_in_force_decides_the_suggested_pitch() -> None:
    page, box = page_with_one_note(position=0)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))
    first_measure = score.parts[0].measures[0]
    octave_down_measure = replace(
        first_measure,
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE_OCTAVE_DOWN),),
    )
    octave_down_score = score_of(octave_down_measure)

    (issue,) = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page}).issues_of_score(
        octave_down_score
    )

    assert suggested_pitch(issue) == Pitch(step=Step.E, alteration=0, octave=3)


def test_note_whose_box_holds_no_head_is_skipped() -> None:
    page, _ = page_with_one_note(position=0)
    empty_box = BoundingBox(x0=0.8, y0=0.3, x1=0.85, y1=0.5)
    score = score_with_one_note(pitch=D4, bounding_box=empty_box)

    assert NoteHeadPositionLayer(settings=SETTINGS, pages={1: page}).issues_of_score(score) == ()


@pytest.mark.parametrize("head_position", [0, -0.5])
def test_no_issue_stays_open_after_accepting_the_fix(head_position: float) -> None:
    page, box = page_with_one_note(position=head_position)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})
    (issue,) = layer.issues_of_score(score)
    fix = issue.suggested_action
    assert isinstance(fix, SuggestedFix)

    fixed_score = apply_suggested_fix(score=score, fix=fix)
    open_issues = open_issues_in_review_order(
        issues=layer.issues_of_score(fixed_score), decided_issue_ids=frozenset({issue.issue_id})
    )

    assert open_issues == ()


@pytest.mark.anyio
async def test_layer_runs_the_measuring_off_the_event_loop() -> None:
    page, box = page_with_one_note(position=0)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})

    assert layer.name == NOTE_HEAD_CHECK_NAME
    assert await layer.run(score) == layer.issues_of_score(score)


def test_low_note_without_a_short_line_is_flagged_as_the_note_just_below_the_staff() -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    # Hangs as low as the next position, so its distance alone would not tell D4 from C4.
    head_bottom = STAFF.y_of_position(position=-1.5, x=500)
    page[round(head_bottom) - 8 : round(head_bottom) + 9, 492:509] = PEN
    box = PixelBox(left=490, top=round(head_bottom) - 9, right=510, bottom=round(head_bottom) + 50)
    ink = ink_of(page)
    analyzed_page = AnalyzedPage(ink=ink, staves=find_staves(ink))
    score = score_with_one_note(
        pitch=Pitch(step=Step.C, alteration=0, octave=4),
        bounding_box=relative_box(box=box, page=analyzed_page),
    )
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: analyzed_page})

    (issue,) = layer.issues_of_score(score)

    assert suggested_pitch(issue) == D4
