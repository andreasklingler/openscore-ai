from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.review.handling.apply_fix import (
    apply_suggested_fix,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.review.model.issue_order import (
    open_issues_in_review_order,
)
from app.domain.review.model.issues import (
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    NoteReading,
    Provenance,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
)
from app.domain.score.marks.directions import (
    ClefChange,
    DirectionPlace,
)
from app.domain.score.model.events import (
    Chord,
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from app.imaging.notes.note_head_check import (
    NOTE_HEAD_CHECK_NAME,
    NoteHeadCheckSettings,
    NoteHeadFinding,
    NoteHeadPositionLayer,
    finding_of_measurement,
    pixel_box_on_page,
)
from app.imaging.notes.note_heads import (
    PixelBox,
)
from app.imaging.pixels.page_analysis import (
    AnalyzedPage,
)
from app.imaging.pixels.staff_lines import (
    find_staves,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    measure_with_events,
    quarter_rest,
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


def test_suggested_pitch_takes_the_alteration_from_the_key_signature() -> None:
    page, box = page_with_one_note(position=4)
    a4 = Pitch(step=Step.A, alteration=0, octave=4)
    score = score_with_one_note(
        pitch=a4,
        bounding_box=relative_box(box=box, page=page),
        key_signature=KeySignature(fifths=-1),
    )

    (issue,) = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page}).issues_of_score(score)

    assert suggested_pitch(issue) == Pitch(step=Step.B, alteration=-1, octave=4)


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


def test_note_on_a_page_without_an_image_is_skipped() -> None:
    page, box = page_with_one_note(position=0)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))

    assert NoteHeadPositionLayer(settings=SETTINGS, pages={}).issues_of_score(score) == ()


def test_note_whose_box_holds_no_head_is_skipped() -> None:
    page, _ = page_with_one_note(position=0)
    empty_box = BoundingBox(x0=0.8, y0=0.3, x1=0.85, y1=0.5)
    score = score_with_one_note(pitch=D4, bounding_box=empty_box)

    assert NoteHeadPositionLayer(settings=SETTINGS, pages={1: page}).issues_of_score(score) == ()


def test_issue_keeps_its_id_whatever_the_pitch() -> None:
    (issue_for_d4,) = issues_for(pitch=D4, head_position=-0.5)
    (issue_for_f4,) = issues_for(pitch=F4, head_position=0)

    assert issue_for_d4.issue_id == issue_for_f4.issue_id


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


def test_no_issue_stays_open_after_keeping_the_reading() -> None:
    page, box = page_with_one_note(position=0)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})
    (issue,) = layer.issues_of_score(score)

    open_issues = open_issues_in_review_order(
        issues=layer.issues_of_score(score), decided_issue_ids=frozenset({issue.issue_id})
    )

    assert open_issues == ()


@pytest.mark.anyio
async def test_layer_runs_the_measuring_off_the_event_loop() -> None:
    page, box = page_with_one_note(position=0)
    score = score_with_one_note(pitch=D4, bounding_box=relative_box(box=box, page=page))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})

    assert layer.name == NOTE_HEAD_CHECK_NAME
    assert await layer.run(score) == layer.issues_of_score(score)


@pytest.mark.parametrize(
    ("measured_position", "read_position", "expected_finding"),
    [
        (0.1, 0, None),
        (-0.35, 0, None),
        (0.5, 0, NoteHeadFinding(is_unclear=True, suggested_position=1)),
        (-0.6, 0, NoteHeadFinding(is_unclear=True, suggested_position=-1)),
        (1.05, 0, NoteHeadFinding(is_unclear=False, suggested_position=1)),
        (-2.4, 0, NoteHeadFinding(is_unclear=False, suggested_position=-2)),
        (1.5, 0, NoteHeadFinding(is_unclear=False, suggested_position=2)),
    ],
)
def test_finding_depends_on_the_distance_between_head_and_reading(
    measured_position: float, read_position: int, expected_finding: NoteHeadFinding | None
) -> None:
    finding = finding_of_measurement(
        measured_position=measured_position, read_position=read_position, settings=SETTINGS
    )

    assert finding == expected_finding


def test_relative_box_becomes_pixels_of_the_page() -> None:
    page, _ = page_with_one_note(position=0)

    box = pixel_box_on_page(
        bounding_box=BoundingBox(x0=0.25, y0=0.5, x1=0.5, y1=0.75), page_size=page.size
    )

    assert box == PixelBox(left=300, top=300, right=600, bottom=450)


def test_note_outside_every_staff_is_skipped() -> None:
    page, _ = page_with_one_note(position=0)
    box_in_the_title = BoundingBox(x0=0.1, y0=0.0, x1=0.15, y1=0.05)
    score = score_with_one_note(pitch=D4, bounding_box=box_in_the_title)

    assert NoteHeadPositionLayer(settings=SETTINGS, pages={1: page}).issues_of_score(score) == ()


@pytest.mark.parametrize(
    ("unclear_distance", "wrong_position_distance"),
    [(0.0, 0.75), (0.8, 0.75), (0.3, 0.5)],
)
def test_settings_reject_thresholds_that_make_no_sense(
    unclear_distance: float, wrong_position_distance: float
) -> None:
    with pytest.raises(ValueError, match="distance"):
        NoteHeadCheckSettings(
            unclear_distance=unclear_distance, wrong_position_distance=wrong_position_distance
        )


@pytest.mark.parametrize("measured_position", [0.45, -0.7])
def test_default_settings_do_not_flag_a_head_between_two_positions(
    measured_position: float,
) -> None:
    finding = finding_of_measurement(
        measured_position=measured_position, read_position=0, settings=NoteHeadCheckSettings()
    )

    assert finding is None


@pytest.mark.parametrize("measured_position", [0.75, 0.8])
def test_default_settings_flag_a_head_on_another_position(measured_position: float) -> None:
    finding = finding_of_measurement(
        measured_position=measured_position, read_position=0, settings=NoteHeadCheckSettings()
    )

    assert finding == NoteHeadFinding(is_unclear=False, suggested_position=1)


def chord_issues(*, share_one_box: bool) -> tuple[ReviewIssue, ...]:
    """Both notes of a chord are read as B4; the only head on the page is a D5's."""
    page, box = page_with_one_note(position=6.0)
    head_box = relative_box(box=box, page=page)
    other_box = head_box if share_one_box else BoundingBox(x0=0.01, y0=0.01, x1=0.02, y1=0.02)
    notes = tuple(
        Note(
            element_id=element_id_from_text(f"{NOTE_ID}-n{number}"),
            pitch=Pitch(step=Step.B, alteration=0, octave=4),
            duration=QUARTER,
            provenance=Provenance(page_number=1, bounding_box=bounding_box, confidence=0.9),
        )
        for number, bounding_box in enumerate((head_box, other_box), start=1)
    )
    score = score_of(measure_with_events(index=0, events=(Chord(notes=notes),)))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})
    return layer.issues_of_score(score)


def test_chord_note_with_its_own_box_is_measured() -> None:
    issues = chord_issues(share_one_box=False)

    assert [issue.target_id for issue in issues] == [f"{NOTE_ID}-n1"]


def test_chord_notes_that_share_a_box_are_skipped() -> None:
    assert chord_issues(share_one_box=True) == ()


def test_a_clef_change_inside_a_measure_decides_the_pitch_after_it() -> None:
    page, box = page_with_one_note(position=0)
    note = Note(
        element_id=element_id_from_text("P1-pg1-m1-v1-e2"),
        pitch=E4,
        duration=QUARTER,
        provenance=Provenance(
            page_number=1, bounding_box=relative_box(box=box, page=page), confidence=0.9
        ),
    )
    rest = quarter_rest("P1-pg1-m1-v1-e1")
    change = ClefChange(place=DirectionPlace(offset=Fraction(1, 4)), clef=Clef.BASS)
    measure = replace(measure_with_events(index=0, events=(rest, note)), directions=(change,))
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: page})

    (issue,) = layer.issues_of_score(score_of(measure))

    # The bottom line is G2 in the bass clef.
    assert suggested_pitch(issue) == Pitch(step=Step.G, alteration=0, octave=2)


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


@pytest.mark.parametrize(
    ("head_position", "read_step"),
    [
        # Read right: a head just below the staff, hanging low.
        (-1.5, Step.D),
        # Too far out to count without a short line: not flagged rather than guessed.
        (-3.0, Step.C),
    ],
)
def test_low_note_that_is_right_or_cannot_be_counted_is_not_flagged(
    head_position: float, read_step: Step
) -> None:
    page = blank_page()
    draw_staff(page=page, staff=STAFF)
    head_y = round(STAFF.y_of_position(position=head_position, x=500))
    page[head_y - 8 : head_y + 9, 492:509] = PEN
    box = PixelBox(left=490, top=head_y - 9, right=510, bottom=head_y + 50)
    ink = ink_of(page)
    analyzed_page = AnalyzedPage(ink=ink, staves=find_staves(ink))
    score = score_with_one_note(
        pitch=Pitch(step=read_step, alteration=0, octave=4),
        bounding_box=relative_box(box=box, page=analyzed_page),
    )
    layer = NoteHeadPositionLayer(settings=SETTINGS, pages={1: analyzed_page})

    assert layer.issues_of_score(score) == ()
