"""Compare a transcribed score with its answer key, for the evaluation of the AI reader.

Answer keys have no boxes, confidence or element ids, and a `Score` must not get fake ones, so
both sides are first turned into the small comparison types of this module. The comparison
itself is pure: an edit distance per voice line, plus counts the evaluation report turns into
rates (docs/spec/modules/evaluation.md).
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.score.events import Note, Rest
from app.domain.score.measure import FIRST_VOICE_NUMBER
from app.domain.score.pitch import Pitch
from app.domain.score.score import Score
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events
from app.domain.validation import InvalidDomainValueError, require_at_least, require_unique

EDIT_COST = 1
"""Inserting, deleting and substituting an event all cost the same."""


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
class ComparedVoiceLine:
    """One voice line of a part as a plain sequence of compared events.

    Attributes:
        voice_number: The voice number the line is paired by, counted from 1.
        events: The events of all measures, in order.
    """

    voice_number: int
    events: tuple[ComparedEvent, ...]

    def __post_init__(self) -> None:
        """Check that the voice number is counted from 1."""
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedScore:
    """A one-part score reduced to what the evaluation compares.

    Attributes:
        measure_count: How many measures the score has.
        voice_lines: The voice lines, each voice number at most once.
    """

    measure_count: int
    voice_lines: tuple[ComparedVoiceLine, ...]

    def __post_init__(self) -> None:
        """Check the measure count and that voice numbers are unique."""
        require_at_least(field_name="measure_count", value=self.measure_count, minimum=0)
        voice_numbers = [voice_line.voice_number for voice_line in self.voice_lines]
        require_unique(field_name="voice numbers", values=voice_numbers)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreComparison:
    """The counts of one transcribed score compared with its answer key.

    Totals over several sheets pool these counts, so they are kept raw; the rates are methods.

    Attributes:
        edit_distance: Inserted, deleted and substituted events, summed over all voice lines.
        answer_key_event_count: Events in the answer key.
        aligned_pair_count: Transcribed and answer-key events aligned with each other (matched
            or substituted).
        equal_length_count: Aligned pairs whose lengths are equal.
        aligned_note_pair_count: Aligned pairs where both events are notes.
        equal_pitch_count: Aligned note pairs whose pitches are equal.
        measure_count_difference: Transcribed minus answer-key measures.
    """

    edit_distance: int
    answer_key_event_count: int
    aligned_pair_count: int
    equal_length_count: int
    aligned_note_pair_count: int
    equal_pitch_count: int
    measure_count_difference: int

    def event_error_rate(self) -> float | None:
        """Edit distance per answer-key event; 0 is perfect. `None` for an empty answer key."""
        return _rate_or_none(part=self.edit_distance, whole=self.answer_key_event_count)

    def pitch_accuracy(self) -> float | None:
        """Share of aligned note pairs with equal pitches; `None` without aligned note pairs."""
        return _rate_or_none(part=self.equal_pitch_count, whole=self.aligned_note_pair_count)

    def length_accuracy(self) -> float | None:
        """Share of aligned pairs with equal lengths; `None` without aligned pairs."""
        return _rate_or_none(part=self.equal_length_count, whole=self.aligned_pair_count)


def _rate_or_none(*, part: int, whole: int) -> float | None:
    """`part / whole`, or `None` when there is nothing to divide by ("n/a" in the report)."""
    if whole == 0:
        return None
    return part / whole


def compared_score_from_score(score: Score) -> ComparedScore:
    """Reduce a transcribed one-part score to its compared voice lines.

    Uses the timed events, so a full-measure rest gets the measure's real length.

    Args:
        score: A score with exactly one part (v1).

    Returns:
        The measure count and one compared voice line per voice number.

    Raises:
        ValueError: If the score has more than one part. Comparing full scores is not part of
            v1, so this is a caller's mistake.
    """
    if len(score.parts) != 1:
        message = f"v1 compares one part, got {len(score.parts)}"
        raise ValueError(message)
    part = score.parts[0]
    voice_lines = tuple(
        _compared_voice_line_from_timed_line(timed_line) for timed_line in timed_events(part)
    )
    return ComparedScore(measure_count=len(part.measures), voice_lines=voice_lines)


def _compared_voice_line_from_timed_line(timed_line: TimedVoiceLine) -> ComparedVoiceLine:
    events: list[ComparedEvent] = []
    for voice_in_measure in timed_line.measures:
        events.extend(_compared_event_from_timed_event(timed) for timed in voice_in_measure.events)
    return ComparedVoiceLine(voice_number=timed_line.voice_number, events=tuple(events))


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

    Voice lines are paired by voice number; a line without a partner counts fully as insertions
    (only transcribed) or deletions (only in the answer key). Each pair is aligned with an edit
    distance, see `_align_voice_line_pair`.

    Args:
        transcribed: What the AI read.
        answer_key: The correct transcription.

    Returns:
        The counts of the comparison, summed over all voice lines.
    """
    voice_line_pairs = _voice_line_pairs(transcribed=transcribed, answer_key=answer_key)
    alignments = [_align_voice_line_pair(voice_line_pair) for voice_line_pair in voice_line_pairs]
    aligned_pairs = [pair for alignment in alignments for pair in alignment.aligned_pairs]
    aligned_note_pairs = [pair for pair in aligned_pairs if pair.are_both_notes()]
    return ScoreComparison(
        edit_distance=sum(alignment.edit_distance for alignment in alignments),
        answer_key_event_count=sum(len(pair.answer_key_events) for pair in voice_line_pairs),
        aligned_pair_count=len(aligned_pairs),
        equal_length_count=sum(1 for pair in aligned_pairs if pair.have_equal_lengths()),
        aligned_note_pair_count=len(aligned_note_pairs),
        equal_pitch_count=sum(1 for pair in aligned_note_pairs if pair.have_equal_pitches()),
        measure_count_difference=transcribed.measure_count - answer_key.measure_count,
    )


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
    *, transcribed: ComparedScore, answer_key: ComparedScore
) -> list[_VoiceLinePair]:
    """Pair the voice lines of both sides by voice number, in voice number order."""
    transcribed_events_by_voice = {
        voice_line.voice_number: voice_line.events for voice_line in transcribed.voice_lines
    }
    answer_key_events_by_voice = {
        voice_line.voice_number: voice_line.events for voice_line in answer_key.voice_lines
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
