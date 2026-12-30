"""The user's changes of what stands under or over a note: its syllable and its articulations."""

from dataclasses import dataclass
from http import HTTPStatus
from itertools import chain

from app.domain.jobs.score_versions import ScoreVersionConflictError
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetArticulations,
    SetDynamic,
    SetLyrics,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.articulation import Articulation, can_stand_on_a_rest
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.lyrics import lyrics_with_written_syllable, written_syllable
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.marks.spanners import SpannerKind
from app.domain.score.model.events import (
    Event,
    Note,
    Rest,
    articulations_of_event,
    notes_and_rests_of_event,
)
from app.domain.score.model.score import Score
from app.domain.score.views.direction_places import direction_place_of, dynamic_at, words_at
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import repeat_marks_of_parts
from app.domain.score.views.spanners_at import is_later, part_with_element, spanner_from
from app.domain.shared.errors import ErrorCode, OpenScoreError
from app.domain.shared.validation import InvalidDomainValueError


@dataclass(frozen=True, slots=True, kw_only=True)
class SyllableChange:
    """The syllable a note is sung on in one verse, written with its hyphens."""

    element_id: ElementId
    expected: EventReading
    verse_number: int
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


@dataclass(frozen=True, slots=True, kw_only=True)
class DynamicChange:
    """The dynamic where a note or rest stands."""

    element_id: ElementId
    expected: EventReading
    expected_dynamic: Dynamic | None
    dynamic: Dynamic | None


@dataclass(frozen=True, slots=True, kw_only=True)
class WordsChange:
    """The tempo or other words where a note or rest stands."""

    element_id: ElementId
    expected: EventReading
    expected_words: str
    words: str
    """Empty removes them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RepeatChange:
    """The repeat signs and ending of the bar a note or rest stands in."""

    element_id: ElementId
    expected: EventReading
    expected_repeat_marks: RepeatMarks
    repeat_marks: RepeatMarks


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeSignatureChange:
    """The time signature from the bar a note or rest stands in."""

    element_id: ElementId
    expected: EventReading
    expected_time_signature: TimeSignature | None
    time_signature: TimeSignature


@dataclass(frozen=True, slots=True, kw_only=True)
class SpannerChange:
    """Where the slur or hairpin that starts at a note or rest ends."""

    element_id: ElementId
    expected: EventReading
    kind: SpannerKind
    expected_end_element_id: ElementId | None
    end_element_id: ElementId | None
    """None removes it."""


AnnotationChange = (
    SyllableChange
    | ArticulationChange
    | DynamicChange
    | WordsChange
    | RepeatChange
    | TimeSignatureChange
    | SpannerChange
)


class ImpossibleCorrectionError(OpenScoreError):
    """The score cannot hold what was asked for."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


def changed_note_error() -> ScoreVersionConflictError:
    """What to raise when the note no longer says what the user saw."""
    message = "This note changed in the meantime; reload the review."
    return ScoreVersionConflictError(message=message)


def annotation_edit(
    *, shown_score: Score, change: AnnotationChange
) -> SetLyrics | SetArticulations | MarkBesideNotes:
    """The edit for a change of a syllable, mark, dynamic, words or slur, if it is still as seen.

    Raises:
        ScoreVersionConflictError: If it changed in the meantime.
        ImpossibleCorrectionError: If the note or rest cannot carry what was asked for.
    """
    if isinstance(change, DynamicChange):
        return _dynamic_edit(shown_score=shown_score, change=change)
    if isinstance(change, WordsChange):
        return _words_edit(shown_score=shown_score, change=change)
    if isinstance(change, RepeatChange):
        return _repeat_edit(shown_score=shown_score, change=change)
    if isinstance(change, TimeSignatureChange):
        return _time_signature_edit(shown_score=shown_score, change=change)
    if isinstance(change, SpannerChange):
        return _spanner_edit(shown_score=shown_score, change=change)
    event = _event_of(score=shown_score, element_id=change.element_id)
    if isinstance(change, ArticulationChange):
        return _articulation_edit(event=event, change=change)
    elements = notes_and_rests_of_event(event)
    element = next(each for each in elements if each.element_id == change.element_id)
    return _syllable_edit(element=element, change=change)


def _dynamic_edit(*, shown_score: Score, change: DynamicChange) -> SetDynamic:
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    if found is None:
        raise changed_note_error()
    if dynamic_at(measure=found.measure, place=found.place) != change.expected_dynamic:
        raise changed_note_error()
    return SetDynamic(
        element_id=change.element_id,
        measure_id=found.measure.element_id,
        place=found.place,
        dynamic=change.dynamic,
    )


def _words_edit(*, shown_score: Score, change: WordsChange) -> SetWords:
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    if found is None:
        raise changed_note_error()
    if words_at(measure=found.measure, place=found.place) != change.expected_words:
        raise changed_note_error()
    return SetWords(
        element_id=change.element_id,
        measure_id=found.measure.element_id,
        place=found.place,
        words=change.words,
    )


def _repeat_edit(*, shown_score: Score, change: RepeatChange) -> SetRepeatSigns:
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    if found is None:
        raise changed_note_error()
    shown = repeat_marks_of_parts(shown_score.parts)[found.measure.index]
    if shown != change.expected_repeat_marks:
        raise changed_note_error()
    return SetRepeatSigns(
        element_id=change.element_id,
        measure_id=found.measure.element_id,
        repeat_marks=change.repeat_marks,
    )


def _time_signature_edit(*, shown_score: Score, change: TimeSignatureChange) -> SetTimeSignature:
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    part = part_with_element(score=shown_score, element_id=change.element_id)
    if found is None or part is None:
        raise changed_note_error()
    shown = effective_signatures(part)[found.measure.index].time_signature
    if shown != change.expected_time_signature:
        raise changed_note_error()
    index = found.measure.index
    times_of_parts = {
        effective_signatures(each)[index].time_signature for each in shown_score.parts
    }
    is_set_in_every_part = times_of_parts == {change.time_signature}
    if is_set_in_every_part:
        message = "The bar already has this time signature."
        raise ImpossibleCorrectionError(message=message)
    return SetTimeSignature(
        element_id=change.element_id,
        measure_id=found.measure.element_id,
        time_signature=change.time_signature,
    )


def _spanner_edit(*, shown_score: Score, change: SpannerChange) -> SetSpanner:
    part = part_with_element(score=shown_score, element_id=change.element_id)
    if part is None:
        raise changed_note_error()
    shown = spanner_from(score=shown_score, element_id=change.element_id, kind=change.kind)
    shown_end_id = None if shown is None else shown.end_element_id
    if shown_end_id != change.expected_end_element_id:
        raise changed_note_error()
    end_id = change.end_element_id
    if end_id == shown_end_id:
        message = "The slur or hairpin is already like this."
        raise ImpossibleCorrectionError(message=message)
    if end_id is not None and not is_later(part=part, element_id=end_id, than=change.element_id):
        message = "A slur or hairpin has to end on a later note of the same voice."
        raise ImpossibleCorrectionError(message=message)
    return SetSpanner(element_id=change.element_id, kind=change.kind, end_element_id=end_id)


def _event_of(*, score: Score, element_id: ElementId) -> Event:
    measures = chain.from_iterable(part.measures for part in score.parts)
    voices = chain.from_iterable(measure.voices for measure in measures)
    for event in chain.from_iterable(voice.events for voice in voices):
        if element_id in (element.element_id for element in notes_and_rests_of_event(event)):
            return event
    raise changed_note_error()


def _syllable_edit(*, element: Note | Rest, change: SyllableChange) -> SetLyrics:
    """Words stand under notes only."""
    if not isinstance(element, Note):
        message = "Only a note can have a syllable."
        raise ImpossibleCorrectionError(message=message)
    shown = written_syllable(lyrics=element.lyrics, verse_number=change.verse_number)
    if shown != change.expected_syllable:
        raise changed_note_error()
    try:
        lyrics = lyrics_with_written_syllable(
            lyrics=element.lyrics, syllable=change.syllable, verse_number=change.verse_number
        )
    except InvalidDomainValueError as error:
        message = "A syllable needs letters, not only hyphens."
        raise ImpossibleCorrectionError(message=message) from error
    return SetLyrics(element_id=change.element_id, lyrics=lyrics)


def _articulation_edit(*, event: Event, change: ArticulationChange) -> SetArticulations:
    if set(articulations_of_event(event)) != set(change.expected_articulations):
        raise changed_note_error()
    if isinstance(event, Rest) and not can_stand_on_a_rest(change.articulations):
        message = "A rest can only have a fermata."
        raise ImpossibleCorrectionError(message=message)
    return SetArticulations(element_id=change.element_id, articulations=change.articulations)
