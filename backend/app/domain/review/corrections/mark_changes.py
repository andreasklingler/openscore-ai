"""The user's changes of what stands under or over a note: its syllable and its articulations."""

from dataclasses import dataclass
from http import HTTPStatus
from itertools import chain

from app.domain.jobs.score_versions import ScoreVersionConflictError
from app.domain.review.model.edits import SetArticulations, SetLyrics
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import lyrics_with_written_syllable, written_syllable
from app.domain.score.model.events import Note, Rest, articulations_of
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.domain.shared.validation import InvalidDomainValueError


@dataclass(frozen=True, slots=True, kw_only=True)
class SyllableChange:
    """The syllable a note is sung on, first verse, written with its hyphens."""

    element_id: ElementId
    expected: EventReading
    expected_syllable: str
    syllable: str
    """Empty removes the syllable."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticulationChange:
    """The articulations of a note; of a rest, only a fermata."""

    element_id: ElementId
    expected: EventReading
    expected_articulations: tuple[Articulation, ...]
    articulations: tuple[Articulation, ...]


MarkChange = SyllableChange | ArticulationChange


class ImpossibleCorrectionError(OpenScoreError):
    """The score cannot hold what was asked for."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


def changed_note_error() -> ScoreVersionConflictError:
    """What to raise when the note no longer says what the user saw."""
    message = "This note changed in the meantime; reload the review."
    return ScoreVersionConflictError(message=message)


def mark_edit(*, shown_score: Score, change: MarkChange) -> SetLyrics | SetArticulations:
    """The edit for a change of a mark, if the mark is still as the user saw it.

    Raises:
        ScoreVersionConflictError: If the mark changed in the meantime.
        ImpossibleCorrectionError: If the note or rest cannot carry what was asked for.
    """
    element = _element_of(score=shown_score, element_id=change.element_id)
    if isinstance(change, SyllableChange):
        return _syllable_edit(element=element, change=change)
    return _articulation_edit(element=element, change=change)


def _element_of(*, score: Score, element_id: ElementId) -> Note | Rest:
    measures = chain.from_iterable(part.measures for part in score.parts)
    for element in chain.from_iterable(map(notes_and_rests_of_measure, measures)):
        if element.element_id == element_id:
            return element
    raise changed_note_error()


def _syllable_edit(*, element: Note | Rest, change: SyllableChange) -> SetLyrics:
    """Words stand under notes only."""
    if not isinstance(element, Note):
        message = "Only a note can have a syllable."
        raise ImpossibleCorrectionError(message=message)
    if written_syllable(element.lyrics) != change.expected_syllable:
        raise changed_note_error()
    try:
        lyrics = lyrics_with_written_syllable(lyrics=element.lyrics, syllable=change.syllable)
    except InvalidDomainValueError as error:
        message = "A syllable needs letters, not only hyphens."
        raise ImpossibleCorrectionError(message=message) from error
    return SetLyrics(element_id=change.element_id, lyrics=lyrics)


def _articulation_edit(*, element: Note | Rest, change: ArticulationChange) -> SetArticulations:
    """A rest can only be held with a fermata."""
    if set(articulations_of(element)) != set(change.expected_articulations):
        raise changed_note_error()
    is_only_a_fermata = set(change.articulations) <= {Articulation.FERMATA}
    if isinstance(element, Rest) and not is_only_a_fermata:
        message = "A rest can only have a fermata."
        raise ImpossibleCorrectionError(message=message)
    return SetArticulations(element_id=change.element_id, articulations=change.articulations)
