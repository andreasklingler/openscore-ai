"""Adding and removing a bar, which the user asks for at a note or rest of it."""

from dataclasses import dataclass
from enum import StrEnum
from itertools import chain, count

from app.domain.review.corrections.user.annotation_changes import (
    ImpossibleCorrectionError,
    changed_note_error,
)
from app.domain.review.model.edits.bar_edit_types import InsertBar, RemoveBar
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.model.score import Score
from app.domain.score.views.direction_places import direction_place_of

FIRST_ADDED_BAR_NUMBER = 901
"""Above every bar number a page is read with, so an added bar never takes a read one's id."""


class BarAction(StrEnum):
    """What happens to the bars at the user's note."""

    INSERT_BEFORE = "insert_before"
    INSERT_AFTER = "insert_after"
    REMOVE = "remove"


@dataclass(frozen=True, slots=True, kw_only=True)
class BarStructureChange:
    """Add a bar next to the bar of a note or rest, or remove that bar."""

    element_id: ElementId
    expected: EventReading
    action: BarAction


@dataclass(frozen=True, slots=True, kw_only=True)
class BarHistory:
    """The saved score and the decisions, which together know the bar ids in use."""

    score: Score
    decisions: tuple[RecordedDecision, ...]


def bar_change_edit(
    *, history: BarHistory, shown_score: Score, change: BarStructureChange
) -> InsertBar | RemoveBar:
    """The edit for every part.

    Raises:
        ScoreVersionConflictError: If the note is gone.
        ImpossibleCorrectionError: If the only bar is to be removed.
    """
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    if found is None:
        raise changed_note_error()
    measure_id = found.measure.element_id
    if change.action is BarAction.REMOVE:
        if len(shown_score.parts[0].measures) == 1:
            message = "The only bar of a piece cannot be removed."
            raise ImpossibleCorrectionError(message=message)
        return RemoveBar(element_id=measure_id, note_id=change.element_id)
    return InsertBar(
        element_id=measure_id,
        note_id=change.element_id,
        is_after=change.action is BarAction.INSERT_AFTER,
        bar_number=_free_bar_number(history),
    )


def _free_bar_number(history: BarHistory) -> int:
    """The lowest free number, so that a redo after an undo makes the same bar."""
    measures = chain.from_iterable(part.measures for part in history.score.parts)
    used_numbers = {int(measure.element_id.rsplit("-m", maxsplit=1)[1]) for measure in measures}
    edits = chain.from_iterable(decision.accepted_edits for decision in history.decisions)
    used_numbers |= {edit.bar_number for edit in edits if isinstance(edit, InsertBar)}
    return next(number for number in count(FIRST_ADDED_BAR_NUMBER) if number not in used_numbers)
