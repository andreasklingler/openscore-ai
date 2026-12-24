"""Compare the marks of a transcribed part with those of its answer key.

A mark is a dynamic, words, a rehearsal mark, a clef change, an articulation, a slur or a
hairpin. It counts as found when the answer key holds the same mark at the same place. Marks
are counted apart from the events, so a missing dot does not change the event error rate
(docs/spec/modules/evaluation.md#marks).
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import assert_never

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.directions import (
    ClefChange,
    Direction,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.spanners import (
    SpannerKind,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
    timed_events,
)


class MarkCategory(StrEnum):
    """The kind of a compared mark; the report counts each kind on its own."""

    DYNAMIC = "dynamic"
    WORDS = "words"
    REHEARSAL = "rehearsal"
    CLEF = "clef"
    ARTICULATION = "articulation"
    SLUR = "slur"
    CRESCENDO = "crescendo"
    DIMINUENDO = "diminuendo"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedMark:
    """A mark reduced to what the evaluation compares. The staff is not compared.

    Attributes:
        category: The kind of mark.
        position: Where it stands, or where a slur or hairpin starts.
        value: Which dynamic, clef or articulation it is, or its text; empty for a slur or
            hairpin.
        end_position: Where a slur or hairpin ends; `None` for every other mark.
        voice_number: The voice of the note an articulation, slur or hairpin belongs to;
            `None` for a mark of the whole measure. Not compared.
    """

    category: MarkCategory
    position: ScorePosition
    value: str = ""
    end_position: ScorePosition | None = None
    voice_number: int | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkCounts:
    """The raw counts of one kind of mark.

    Attributes:
        category: The kind of mark.
        matched_count: Marks both sides hold.
        transcribed_count: Marks the AI read.
        answer_key_count: Marks in the answer key.
    """

    category: MarkCategory
    matched_count: int
    transcribed_count: int
    answer_key_count: int


def words_value(text: str) -> str:
    """Words as they are compared: without case and extra spaces."""
    return " ".join(text.split()).casefold()


def count_marks(
    *, transcribed: Iterable[ComparedMark], answer_key: Iterable[ComparedMark]
) -> tuple[MarkCounts, ...]:
    """Count the found marks of each kind that either side holds.

    Args:
        transcribed: The marks the AI read.
        answer_key: The correct marks.

    Returns:
        One count per kind, in the order of `MarkCategory`.
    """
    transcribed_marks = Counter(transcribed)
    answer_key_marks = Counter(answer_key)
    matched_marks = transcribed_marks & answer_key_marks
    matched_counts = _counts_by_category(matched_marks)
    transcribed_counts = _counts_by_category(transcribed_marks)
    answer_key_counts = _counts_by_category(answer_key_marks)
    return tuple(
        MarkCounts(
            category=category,
            matched_count=matched_counts[category],
            transcribed_count=transcribed_counts[category],
            answer_key_count=answer_key_counts[category],
        )
        for category in MarkCategory
        if transcribed_counts[category] or answer_key_counts[category]
    )


def sum_mark_counts(counts: Iterable[MarkCounts]) -> tuple[MarkCounts, ...]:
    """Pool counts per kind, e.g. over parts or sheets, in the order of `MarkCategory`."""
    counts_by_category: dict[MarkCategory, list[MarkCounts]] = {}
    for mark_counts in counts:
        counts_by_category.setdefault(mark_counts.category, []).append(mark_counts)
    return tuple(
        MarkCounts(
            category=category,
            matched_count=sum(item.matched_count for item in counts_by_category[category]),
            transcribed_count=sum(item.transcribed_count for item in counts_by_category[category]),
            answer_key_count=sum(item.answer_key_count for item in counts_by_category[category]),
        )
        for category in MarkCategory
        if category in counts_by_category
    )


def _counts_by_category(marks: Counter[ComparedMark]) -> Counter[MarkCategory]:
    category_counts: Counter[MarkCategory] = Counter()
    for mark, count in marks.items():
        category_counts[mark.category] += count
    return category_counts


def compared_marks_of_part(part: Part) -> tuple[ComparedMark, ...]:
    """Collect every mark of a transcribed part with its place.

    A slur or hairpin whose end is not among the part's events is left out, as in the export.
    """
    timed_part_events = [
        _VoicedEvent(voice_number=voice_line.voice_number, timed_event=timed_event)
        for voice_line in timed_events(part)
        for voice_in_measure in voice_line.measures
        for timed_event in voice_in_measure.events
    ]
    return (
        *_direction_marks(part),
        *_articulation_marks(timed_part_events),
        *_spanner_marks(part=part, timed_part_events=timed_part_events),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoicedEvent:
    """A timed event and the voice line it is on."""

    voice_number: int
    timed_event: TimedEvent


def _direction_marks(part: Part) -> Iterator[ComparedMark]:
    for measure_index, measure in enumerate(part.measures):
        for direction in measure.directions:
            position = ScorePosition(measure_index=measure_index, offset=direction.place.offset)
            yield _direction_mark(direction=direction, position=position)


def _direction_mark(*, direction: Direction, position: ScorePosition) -> ComparedMark:
    match direction:
        case DynamicMark():
            category, value = MarkCategory.DYNAMIC, direction.dynamic.value
        case WordsMark():
            category, value = MarkCategory.WORDS, words_value(direction.text)
        case RehearsalMark():
            category, value = MarkCategory.REHEARSAL, direction.text.strip()
        case ClefChange():
            category, value = MarkCategory.CLEF, direction.clef.value
        case _:
            assert_never(direction)
    return ComparedMark(category=category, position=position, value=value)


def _articulation_marks(timed_part_events: list[_VoicedEvent]) -> Iterator[ComparedMark]:
    """One mark per articulation of a note or chord."""
    for voiced_event in timed_part_events:
        timed_event = voiced_event.timed_event
        for articulation in sorted(_articulations_of(timed_event.event)):
            yield ComparedMark(
                category=MarkCategory.ARTICULATION,
                position=timed_event.position,
                value=articulation.value,
                voice_number=voiced_event.voice_number,
            )


def _articulations_of(event: Event) -> set[Articulation]:
    match event:
        case Note():
            return set(event.articulations)
        case Chord():
            return {articulation for note in event.notes for articulation in note.articulations}
        case Rest():
            return set()
        case _:
            assert_never(event)


def _spanner_marks(*, part: Part, timed_part_events: list[_VoicedEvent]) -> Iterator[ComparedMark]:
    events_by_element_id = _events_by_element_id(timed_part_events)
    for spanner in part.spanners:
        start = events_by_element_id.get(spanner.start_element_id)
        end = events_by_element_id.get(spanner.end_element_id)
        if start is None or end is None:
            continue
        yield ComparedMark(
            category=_spanner_category(spanner.kind),
            position=start.timed_event.position,
            end_position=end.timed_event.position,
            voice_number=start.voice_number,
        )


def _spanner_category(kind: SpannerKind) -> MarkCategory:
    match kind:
        case SpannerKind.SLUR:
            return MarkCategory.SLUR
        case SpannerKind.CRESCENDO:
            return MarkCategory.CRESCENDO
        case SpannerKind.DIMINUENDO:
            return MarkCategory.DIMINUENDO
        case _:
            assert_never(kind)


def _events_by_element_id(timed_part_events: list[_VoicedEvent]) -> dict[ElementId, _VoicedEvent]:
    """The event of every note and rest; the notes of a chord share theirs."""
    events_by_element_id: dict[ElementId, _VoicedEvent] = {}
    for voiced_event in timed_part_events:
        event = voiced_event.timed_event.event
        notes_or_rest = event.notes if isinstance(event, Chord) else (event,)
        for note_or_rest in notes_or_rest:
            events_by_element_id[note_or_rest.element_id] = voiced_event
    return events_by_element_id
