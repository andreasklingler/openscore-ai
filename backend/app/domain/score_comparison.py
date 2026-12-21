"""Compare a transcribed score with its answer key, for the evaluation of the AI reader.

Answer keys have no boxes, confidence or element ids, and a `Score` must not get fake ones, so
both sides are first turned into the small comparison types of this module. The comparison
itself is pure: parts are paired by their place in score order, voice lines within a part by
voice number; an edit distance per voice line pair, plus counts the evaluation report turns into
rates (docs/spec/modules/evaluation.md).
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.score.events import Note, Rest
from app.domain.score.measure import FIRST_MEASURE_INDEX, FIRST_VOICE_NUMBER
from app.domain.score.pitch import Pitch
from app.domain.score.score import Part, Score
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events
from app.domain.validation import InvalidDomainValueError, require_at_least, require_unique

EDIT_COST = 1
"""Inserting, deleting and substituting an event all cost the same."""

FIRST_PART_NUMBER = 1
"""Part numbers in the comparison count from 1, in score order."""


class ComparedEventKind(StrEnum):
    """Whether a compared event is a note or a rest."""

    NOTE = "note"
    REST = "rest"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedEvent:
    """A note or rest reduced to what the evaluation compares.

    Ties are ignored in v1: tied notes stay separate events, as written.

    Attributes:
        kind: Note or rest.
        pitch: The sounding pitch of a note; `None` for a rest.
        length: How long the event lasts, as a fraction of a whole note. A full-measure rest
            lasts the measure's length.
    """

    kind: ComparedEventKind
    pitch: Pitch | None
    length: Fraction

    def __post_init__(self) -> None:
        """Check that notes have a pitch, rests have none, and the length is positive."""
        is_note = self.kind == ComparedEventKind.NOTE
        has_pitch = self.pitch is not None
        if is_note and not has_pitch:
            message = "a note must have a pitch"
            raise InvalidDomainValueError(message)
        if not is_note and has_pitch:
            message = "a rest must not have a pitch"
            raise InvalidDomainValueError(message)
        if self.length <= 0:
            message = f"length must be positive, got {self.length}"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedVoiceInMeasure:
    """The compared events of one voice in one measure.

    Attributes:
        measure_index: The measure, counted from 0, the same in every part.
        events: The events in time order.
    """

    measure_index: int
    events: tuple[ComparedEvent, ...]

    def __post_init__(self) -> None:
        """Check that the measure index is counted from 0."""
        require_at_least(
            field_name="measure_index", value=self.measure_index, minimum=FIRST_MEASURE_INDEX
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedVoiceLine:
    """One voice line of a part: its voice in each measure that has one.

    Attributes:
        voice_number: The voice number the line is paired by, counted from 1.
        measures: The voice in each measure that has one, in measure order.
    """

    voice_number: int
    measures: tuple[ComparedVoiceInMeasure, ...]

    def __post_init__(self) -> None:
        """Check the voice number and that the measures are in order, each once."""
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )
        measure_indexes = [voice_in_measure.measure_index for voice_in_measure in self.measures]
        if measure_indexes != sorted(set(measure_indexes)):
            message = f"measure indexes must be increasing, got {measure_indexes}"
            raise InvalidDomainValueError(message)

    def events(self) -> tuple[ComparedEvent, ...]:
        """The events of all measures, in order."""
        return tuple(
            event for voice_in_measure in self.measures for event in voice_in_measure.events
        )

    def events_in_measures(self, measure_indexes: frozenset[int]) -> tuple[ComparedEvent, ...]:
        """The events of the given measures, in order."""
        measures_wanted = [
            voice_in_measure
            for voice_in_measure in self.measures
            if voice_in_measure.measure_index in measure_indexes
        ]
        return tuple(
            event for voice_in_measure in measures_wanted for event in voice_in_measure.events
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedPart:
    """One part reduced to what the evaluation compares.

    Attributes:
        name: The part name, shown in the report next to the part number.
        voice_lines: The voice lines, each voice number at most once.
    """

    name: str
    voice_lines: tuple[ComparedVoiceLine, ...]

    def __post_init__(self) -> None:
        """Check that voice numbers are unique."""
        voice_numbers = [voice_line.voice_number for voice_line in self.voice_lines]
        require_unique(field_name="voice numbers", values=voice_numbers)

    def events_in_measures(self, measure_indexes: frozenset[int]) -> tuple[ComparedEvent, ...]:
        """The events of the given measures, voice line after voice line."""
        ordered_voice_lines = sorted(self.voice_lines, key=lambda line: line.voice_number)
        return tuple(
            event
            for voice_line in ordered_voice_lines
            for event in voice_line.events_in_measures(measure_indexes)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedScore:
    """A score reduced to what the evaluation compares.

    Attributes:
        measure_count: How many measures each part has.
        parts: The parts in score order; parts are paired by their place in this tuple.
    """

    measure_count: int
    parts: tuple[ComparedPart, ...]

    def __post_init__(self) -> None:
        """Check the measure count."""
        require_at_least(field_name="measure_count", value=self.measure_count, minimum=0)

    def event_count(self) -> int:
        """Count the events of every voice line of every part."""
        return sum(
            len(voice_line.events()) for part in self.parts for voice_line in part.voice_lines
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EventCounts:
    """The event counts of a comparison, for one part or summed over all parts.

    Totals over several parts or sheets pool these counts, so they are kept raw; the rates are
    methods.

    Attributes:
        edit_distance: Inserted, deleted and substituted events, summed over the voice lines.
        answer_key_event_count: Events in the answer key.
        aligned_pair_count: Transcribed and answer-key events aligned with each other (matched
            or substituted).
        equal_length_count: Aligned pairs whose lengths are equal.
        aligned_note_pair_count: Aligned pairs where both events are notes.
        equal_pitch_count: Aligned note pairs whose pitches are equal.
    """

    edit_distance: int
    answer_key_event_count: int
    aligned_pair_count: int
    equal_length_count: int
    aligned_note_pair_count: int
    equal_pitch_count: int

    def event_error_rate(self) -> float | None:
        """Edit distance per answer-key event; 0 is perfect. `None` for an empty answer key."""
        return _rate_or_none(part=self.edit_distance, whole=self.answer_key_event_count)

    def pitch_accuracy(self) -> float | None:
        """Share of aligned note pairs with equal pitches; `None` without aligned note pairs."""
        return _rate_or_none(part=self.equal_pitch_count, whole=self.aligned_note_pair_count)

    def length_accuracy(self) -> float | None:
        """Share of aligned pairs with equal lengths; `None` without aligned pairs."""
        return _rate_or_none(part=self.equal_length_count, whole=self.aligned_pair_count)


NO_EVENT_COUNTS = EventCounts(
    edit_distance=0,
    answer_key_event_count=0,
    aligned_pair_count=0,
    equal_length_count=0,
    aligned_note_pair_count=0,
    equal_pitch_count=0,
)
"""The counts of comparing nothing; the start of a sum."""


def sum_event_counts(event_counts: Iterable[EventCounts]) -> EventCounts:
    """Pool event counts, e.g. of all parts of a sheet or of all sheets of a run."""
    total = NO_EVENT_COUNTS
    for counts in event_counts:
        total = EventCounts(
            edit_distance=total.edit_distance + counts.edit_distance,
            answer_key_event_count=total.answer_key_event_count + counts.answer_key_event_count,
            aligned_pair_count=total.aligned_pair_count + counts.aligned_pair_count,
            equal_length_count=total.equal_length_count + counts.equal_length_count,
            aligned_note_pair_count=total.aligned_note_pair_count + counts.aligned_note_pair_count,
            equal_pitch_count=total.equal_pitch_count + counts.equal_pitch_count,
        )
    return total


@dataclass(frozen=True, slots=True, kw_only=True)
class PartComparison:
    """The counts of one part position: the transcribed and answer-key parts at that place.

    Attributes:
        part_number: The place of the part in score order, counted from 1.
        transcribed_part_name: The name of the transcribed part; `None` if the AI read fewer
            parts.
        answer_key_part_name: The name of the answer-key part; `None` if the AI read more parts.
        event_counts: The counts over the voice lines of this part position.
    """

    part_number: int
    transcribed_part_name: str | None
    answer_key_part_name: str | None
    event_counts: EventCounts


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreComparison:
    """The counts of one transcribed score compared with its answer key.

    Attributes:
        event_counts: The counts summed over all parts.
        part_comparisons: The counts per part position, in score order.
        measure_count_difference: Transcribed minus answer-key measures.
    """

    event_counts: EventCounts
    part_comparisons: tuple[PartComparison, ...]
    measure_count_difference: int


def _rate_or_none(*, part: int, whole: int) -> float | None:
    """`part / whole`, or `None` when there is nothing to divide by ("n/a" in the report)."""
    if whole == 0:
        return None
    return part / whole


def compared_score_from_score(score: Score) -> ComparedScore:
    """Reduce a transcribed score to its compared parts and voice lines.

    Uses the timed events, so a full-measure rest gets the measure's real length.

    Args:
        score: The assembled score, with any number of parts.

    Returns:
        The measure count and the compared parts, in score order.
    """
    compared_parts = tuple(_compared_part_from_part(part) for part in score.parts)
    measure_count = len(score.parts[0].measures)
    return ComparedScore(measure_count=measure_count, parts=compared_parts)


def _compared_part_from_part(part: Part) -> ComparedPart:
    voice_lines = tuple(
        _compared_voice_line_from_timed_line(timed_line) for timed_line in timed_events(part)
    )
    return ComparedPart(name=part.name, voice_lines=voice_lines)


def _compared_voice_line_from_timed_line(timed_line: TimedVoiceLine) -> ComparedVoiceLine:
    compared_measures = tuple(
        ComparedVoiceInMeasure(
            measure_index=voice_in_measure.measure_index,
            events=tuple(
                _compared_event_from_timed_event(timed) for timed in voice_in_measure.events
            ),
        )
        for voice_in_measure in timed_line.measures
    )
    return ComparedVoiceLine(voice_number=timed_line.voice_number, measures=compared_measures)


def _compared_event_from_timed_event(timed_event: TimedEvent) -> ComparedEvent:
    event = timed_event.event
    match event:
        case Note():
            return ComparedEvent(
                kind=ComparedEventKind.NOTE, pitch=event.pitch, length=timed_event.length
            )
        case Rest():
            return ComparedEvent(kind=ComparedEventKind.REST, pitch=None, length=timed_event.length)
        case _:
            assert_never(event)


def compare_scores(*, transcribed: ComparedScore, answer_key: ComparedScore) -> ScoreComparison:
    """Compare a transcribed score with its answer key.

    Parts are paired by their place in score order, and within a part pair voice lines by
    voice number. A part or line without a partner counts fully as insertions (only
    transcribed) or deletions (only in the answer key). Each line pair is aligned with an edit
    distance, see `_align_voice_line_pair`.

    Args:
        transcribed: What the AI read.
        answer_key: The correct transcription.

    Returns:
        The counts per part position and summed over all parts.
    """
    part_count = max(len(transcribed.parts), len(answer_key.parts))
    part_comparisons = tuple(
        _compare_parts(
            part_number=part_index + FIRST_PART_NUMBER,
            transcribed=_part_at_or_none(parts=transcribed.parts, index=part_index),
            answer_key=_part_at_or_none(parts=answer_key.parts, index=part_index),
        )
        for part_index in range(part_count)
    )
    return ScoreComparison(
        event_counts=sum_event_counts(
            part_comparison.event_counts for part_comparison in part_comparisons
        ),
        part_comparisons=part_comparisons,
        measure_count_difference=transcribed.measure_count - answer_key.measure_count,
    )


def edit_distance_of_events(
    *, transcribed: tuple[ComparedEvent, ...], answer_key: tuple[ComparedEvent, ...]
) -> int:
    """The edit distance of two event sequences: insert, delete and substitute all cost 1."""
    voice_line_pair = _VoiceLinePair(transcribed_events=transcribed, answer_key_events=answer_key)
    return _align_voice_line_pair(voice_line_pair).edit_distance


def _part_at_or_none(*, parts: tuple[ComparedPart, ...], index: int) -> ComparedPart | None:
    if index < len(parts):
        return parts[index]
    return None


def _compare_parts(
    *, part_number: int, transcribed: ComparedPart | None, answer_key: ComparedPart | None
) -> PartComparison:
    """Compare the voice lines of one part position; a missing part has no lines."""
    voice_line_pairs = _voice_line_pairs(
        transcribed_lines=_voice_lines_or_none(transcribed),
        answer_key_lines=_voice_lines_or_none(answer_key),
    )
    alignments = [_align_voice_line_pair(voice_line_pair) for voice_line_pair in voice_line_pairs]
    aligned_pairs = [pair for alignment in alignments for pair in alignment.aligned_pairs]
    aligned_note_pairs = [pair for pair in aligned_pairs if pair.are_both_notes()]
    event_counts = EventCounts(
        edit_distance=sum(alignment.edit_distance for alignment in alignments),
        answer_key_event_count=sum(len(pair.answer_key_events) for pair in voice_line_pairs),
        aligned_pair_count=len(aligned_pairs),
        equal_length_count=sum(1 for pair in aligned_pairs if pair.have_equal_lengths()),
        aligned_note_pair_count=len(aligned_note_pairs),
        equal_pitch_count=sum(1 for pair in aligned_note_pairs if pair.have_equal_pitches()),
    )
    return PartComparison(
        part_number=part_number,
        transcribed_part_name=None if transcribed is None else transcribed.name,
        answer_key_part_name=None if answer_key is None else answer_key.name,
        event_counts=event_counts,
    )


def _voice_lines_or_none(part: ComparedPart | None) -> tuple[ComparedVoiceLine, ...]:
    if part is None:
        return ()
    return part.voice_lines


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceLinePair:
    """The events of both sides for one voice number; a side without the line has none."""

    transcribed_events: tuple[ComparedEvent, ...]
    answer_key_events: tuple[ComparedEvent, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _AlignedPair:
    """A transcribed event aligned with an answer-key event: a match or a substitution."""

    transcribed: ComparedEvent
    answer_key: ComparedEvent

    def are_both_notes(self) -> bool:
        is_transcribed_note = self.transcribed.kind == ComparedEventKind.NOTE
        is_answer_key_note = self.answer_key.kind == ComparedEventKind.NOTE
        return is_transcribed_note and is_answer_key_note

    def have_equal_lengths(self) -> bool:
        return self.transcribed.length == self.answer_key.length

    def have_equal_pitches(self) -> bool:
        return self.transcribed.pitch == self.answer_key.pitch


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceLineAlignment:
    """The cheapest alignment of one voice line pair.

    Attributes:
        edit_distance: The cost of the alignment.
        aligned_pairs: The matched and substituted pairs, in line order.
    """

    edit_distance: int
    aligned_pairs: tuple[_AlignedPair, ...]


def _voice_line_pairs(
    *,
    transcribed_lines: tuple[ComparedVoiceLine, ...],
    answer_key_lines: tuple[ComparedVoiceLine, ...],
) -> list[_VoiceLinePair]:
    """Pair the voice lines of one part position by voice number, in voice number order."""
    transcribed_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in transcribed_lines
    }
    answer_key_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in answer_key_lines
    }
    all_voice_numbers = transcribed_events_by_voice.keys() | answer_key_events_by_voice.keys()
    return [
        _VoiceLinePair(
            transcribed_events=transcribed_events_by_voice.get(voice_number, ()),
            answer_key_events=answer_key_events_by_voice.get(voice_number, ()),
        )
        for voice_number in sorted(all_voice_numbers)
    ]


def _align_voice_line_pair(voice_line_pair: _VoiceLinePair) -> _VoiceLineAlignment:
    """Align a pair with an edit distance: insert, delete and substitute all cost 1.

    Two events are equal when kind, pitch and length match. Among alignments of equal cost,
    the walk back through the cost table prefers substitution, then deletion, then insertion,
    so results are repeatable.
    """
    costs = _edit_distance_table(voice_line_pair)
    aligned_pairs = _aligned_pairs_from_cost_table(costs=costs, voice_line_pair=voice_line_pair)
    answer_key_event_count = len(voice_line_pair.answer_key_events)
    transcribed_event_count = len(voice_line_pair.transcribed_events)
    edit_distance = costs[answer_key_event_count][transcribed_event_count]
    return _VoiceLineAlignment(edit_distance=edit_distance, aligned_pairs=aligned_pairs)


type _CostTable = list[list[int]]
"""`costs[i][j]`: the edit distance of the first i answer-key and first j transcribed events."""


def _edit_distance_table(voice_line_pair: _VoiceLinePair) -> _CostTable:
    """Fill the classic Levenshtein table over events."""
    answer_key_events = voice_line_pair.answer_key_events
    transcribed_events = voice_line_pair.transcribed_events
    costs: _CostTable = [
        [0] * (len(transcribed_events) + 1) for _ in range(len(answer_key_events) + 1)
    ]
    for answer_key_index in range(len(answer_key_events) + 1):
        costs[answer_key_index][0] = answer_key_index * EDIT_COST
    for transcribed_index in range(len(transcribed_events) + 1):
        costs[0][transcribed_index] = transcribed_index * EDIT_COST
    for answer_key_index, answer_key_event in enumerate(answer_key_events, start=1):
        for transcribed_index, transcribed_event in enumerate(transcribed_events, start=1):
            cost_before_diagonal = costs[answer_key_index - 1][transcribed_index - 1]
            diagonal_cost = cost_before_diagonal + _diagonal_step_cost(
                transcribed_event=transcribed_event, answer_key_event=answer_key_event
            )
            deletion_cost = costs[answer_key_index - 1][transcribed_index] + EDIT_COST
            insertion_cost = costs[answer_key_index][transcribed_index - 1] + EDIT_COST
            costs[answer_key_index][transcribed_index] = min(
                diagonal_cost, deletion_cost, insertion_cost
            )
    return costs


def _diagonal_step_cost(
    *, transcribed_event: ComparedEvent, answer_key_event: ComparedEvent
) -> int:
    """0 for a match, the edit cost for a substitution."""
    if transcribed_event == answer_key_event:
        return 0
    return EDIT_COST


class _AlignmentStep(StrEnum):
    """One step back through the cost table."""

    MATCH_OR_SUBSTITUTION = "match_or_substitution"
    DELETION = "deletion"
    INSERTION = "insertion"


@dataclass(frozen=True, slots=True, kw_only=True)
class _TableCell:
    """A cell of the cost table: how many answer-key and transcribed events are covered."""

    answer_key_index: int
    transcribed_index: int

    def is_start(self) -> bool:
        return self.answer_key_index == 0 and self.transcribed_index == 0


def _aligned_pairs_from_cost_table(
    *, costs: _CostTable, voice_line_pair: _VoiceLinePair
) -> tuple[_AlignedPair, ...]:
    """Walk back from the end of the table to its start and collect the diagonal steps."""
    cell = _TableCell(
        answer_key_index=len(voice_line_pair.answer_key_events),
        transcribed_index=len(voice_line_pair.transcribed_events),
    )
    aligned_pairs_from_the_end: list[_AlignedPair] = []
    while not cell.is_start():
        step = _step_back(costs=costs, voice_line_pair=voice_line_pair, cell=cell)
        match step:
            case _AlignmentStep.MATCH_OR_SUBSTITUTION:
                aligned_pair = _AlignedPair(
                    transcribed=voice_line_pair.transcribed_events[cell.transcribed_index - 1],
                    answer_key=voice_line_pair.answer_key_events[cell.answer_key_index - 1],
                )
                aligned_pairs_from_the_end.append(aligned_pair)
                cell = _TableCell(
                    answer_key_index=cell.answer_key_index - 1,
                    transcribed_index=cell.transcribed_index - 1,
                )
            case _AlignmentStep.DELETION:
                cell = replace(cell, answer_key_index=cell.answer_key_index - 1)
            case _AlignmentStep.INSERTION:
                cell = replace(cell, transcribed_index=cell.transcribed_index - 1)
            case _:
                assert_never(step)
    return tuple(reversed(aligned_pairs_from_the_end))


def _step_back(
    *, costs: _CostTable, voice_line_pair: _VoiceLinePair, cell: _TableCell
) -> _AlignmentStep:
    """The first step that explains the cell's cost: substitution, then deletion, then insertion."""
    answer_key_index = cell.answer_key_index
    transcribed_index = cell.transcribed_index
    cell_cost = costs[answer_key_index][transcribed_index]
    can_step_diagonally = answer_key_index > 0 and transcribed_index > 0
    if can_step_diagonally:
        diagonal_step_cost = _diagonal_step_cost(
            transcribed_event=voice_line_pair.transcribed_events[transcribed_index - 1],
            answer_key_event=voice_line_pair.answer_key_events[answer_key_index - 1],
        )
        if costs[answer_key_index - 1][transcribed_index - 1] + diagonal_step_cost == cell_cost:
            return _AlignmentStep.MATCH_OR_SUBSTITUTION
    can_delete = answer_key_index > 0
    if can_delete and costs[answer_key_index - 1][transcribed_index] + EDIT_COST == cell_cost:
        return _AlignmentStep.DELETION
    return _AlignmentStep.INSERTION
