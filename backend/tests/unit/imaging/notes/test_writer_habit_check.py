from app.domain.learning.misreads import MisreadKind
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.review_issue import ReviewIssue, SuggestedFix
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, NoteReading
from app.imaging.notes.writer_habit_check import WriterHabitLayer
from tests.unit.imaging.notes.test_note_head_check import (
    page_with_one_note,
    relative_box,
    score_with_one_note,
)

F4 = Pitch(step=Step.F, alteration=0, octave=4)
E4 = Pitch(step=Step.E, alteration=0, octave=4)
E4_READ_AS_F4 = MisreadKind(written_position=0, steps=1)
EMPTY_PART_OF_THE_PAGE = BoundingBox(x0=0.05, y0=0.8, x1=0.1, y1=0.9)


def _issues(*, bounding_box: BoundingBox | None) -> tuple[ReviewIssue, ...]:
    """Check an F4 whose box holds a head on the first space, or nothing to measure."""
    page, box = page_with_one_note(position=1)
    note_box = bounding_box or relative_box(box=box, page=page)
    layer = WriterHabitLayer(habits=frozenset({E4_READ_AS_F4}), pages={1: page})
    return layer.issues_of_score(score_with_one_note(pitch=F4, bounding_box=note_box))


def test_an_unmeasurable_note_that_fits_a_habit_is_shown_with_the_other_pitch() -> None:
    (issue,) = _issues(bounding_box=EMPTY_PART_OF_THE_PAGE)

    fix = issue.suggested_action
    assert isinstance(fix, SuggestedFix)
    (edit,) = fix.edits
    assert isinstance(edit, ReplaceEvent)
    assert isinstance(edit.replacement, NoteReading)
    assert edit.replacement.pitch == E4


def test_a_measurable_head_is_left_to_the_note_head_check() -> None:
    assert _issues(bounding_box=None) == ()


def test_a_note_that_fits_no_habit_is_not_shown() -> None:
    page, _ = page_with_one_note(position=1)
    layer = WriterHabitLayer(habits=frozenset({E4_READ_AS_F4}), pages={1: page})
    score = score_with_one_note(pitch=E4, bounding_box=EMPTY_PART_OF_THE_PAGE)

    assert layer.issues_of_score(score) == ()
