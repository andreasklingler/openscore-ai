"""Compare a transcribed score with its answer key, for the evaluation of the AI reader.

Answer keys have no boxes, confidence or element ids, and a `Score` must not get fake ones, so
both sides are first turned into the small comparison types of this module. The comparison
itself is pure: parts are paired by their place in score order, voice lines within a part by
voice number; an edit distance per voice line pair, plus counts the evaluation report turns into
rates (docs/spec/modules/evaluation.md).
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.comparison.flagged_elements import (
    FlaggedElements,
)
from app.domain.comparison.flags import (
    NO_FLAG_SCORE,
    FlagCounts,
    FlagScore,
    FlagSource,
    sum_flag_scores,
)
from app.domain.comparison.mark_comparison import (
    ComparedMark,
    MarkCounts,
    compared_marks_of_part,
    count_marks,
    sum_mark_counts,
)
from app.domain.comparison.sequence_alignment import (
    AlignedPair,
    SequencePair,
    align_sequences,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.score_position import (
    FIRST_MEASURE_INDEX,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
    TimedVoiceInMeasure,
    TimedVoiceLine,
    timed_events,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_unique,
)

FIRST_PART_NUMBER = 1
"""Part numbers in the comparison count from 1, in score order."""


class ComparedEventKind(StrEnum):
    """Whether a compared event is a note, a rest or a chord."""

    NOTE = "note"
    REST = "rest"
    CHORD = "chord"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedEvent:
    """A note, rest or chord reduced to what the evaluation compares.

    Ties are ignored in v1: tied notes stay separate events, as written.

    Attributes:
        kind: Note, rest or chord.
        pitch: The written pitch of a note; `None` for a rest or chord.
        length: How long the event lasts, as a fraction of a whole note. A full-measure rest
            lasts the measure's length.
        chord_pitches: The set of written pitches of a chord; empty for a note or rest.
        flagged_by: The parts of the review that flag the event; not compared.
    """

    kind: ComparedEventKind
    pitch: Pitch | None
    length: Fraction
    chord_pitches: frozenset[Pitch] = frozenset()
    flagged_by: frozenset[FlagSource] = field(default=frozenset(), compare=False)

    def __post_init__(self) -> None:
        """Check the pitches that the kind allows and that the length is positive."""
        is_note = self.kind == ComparedEventKind.NOTE
        has_pitch = self.pitch is not None
        if is_note and not has_pitch:
            message = "a note must have a pitch"
            raise InvalidDomainValueError(message)
        if not is_note and has_pitch:
            message = f"a {self.kind} must not have a pitch"
            raise InvalidDomainValueError(message)
        is_chord = self.kind == ComparedEventKind.CHORD
        if is_chord != bool(self.chord_pitches):
            message = "a chord, and only a chord, must have chord pitches"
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
        marks: Dynamics, slurs and the other marks of the part.
        staff_count: The staves the part is written on. A part on one staff may be shared by two
            singers, see `app.domain.comparison.singer_lines`.
        is_split_half: Whether the part is one of the two that a shared staff was split into.
    """

    name: str
    voice_lines: tuple[ComparedVoiceLine, ...]
    marks: tuple[ComparedMark, ...] = ()
    staff_count: int = 1
    is_split_half: bool = False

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
        mark_counts: The counts of the marks, one per kind of mark that either side holds.
        flag_score: How the flags of this part position fit its wrong events.
    """

    part_number: int
    transcribed_part_name: str | None
    answer_key_part_name: str | None
    event_counts: EventCounts
    mark_counts: tuple[MarkCounts, ...] = ()
    # A measure of the review, not of the reading: two readings compare equal without it.
    flag_score: FlagScore = field(default=NO_FLAG_SCORE, compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreComparison:
    """The counts of one transcribed score compared with its answer key.

    Attributes:
        part_comparisons: The counts per part position, in score order.
        measure_count_difference: Transcribed minus answer-key measures.
    """

    part_comparisons: tuple[PartComparison, ...]
    measure_count_difference: int

    def event_counts(self) -> EventCounts:
        """The counts summed over all parts."""
        return sum_event_counts(
            part_comparison.event_counts for part_comparison in self.part_comparisons
        )

    def flag_score(self) -> FlagScore:
        """The flag counts summed over all parts."""
        return sum_flag_scores(
            part_comparison.flag_score for part_comparison in self.part_comparisons
        )

    def mark_counts(self) -> tuple[MarkCounts, ...]:
        """The mark counts summed over all parts, one per kind."""
        return sum_mark_counts(
            mark_counts
            for part_comparison in self.part_comparisons
            for mark_counts in part_comparison.mark_counts
        )


def _rate_or_none(*, part: int, whole: int) -> float | None:
    """`part / whole`, or `None` when there is nothing to divide by ("n/a" in the report)."""
    if whole == 0:
        return None
    return part / whole


def compared_score_from_score(
    score: Score, *, flagged: FlaggedElements | None = None
) -> ComparedScore:
    """Reduce a transcribed score to its compared parts and voice lines.

    Uses the timed events, so a full-measure rest gets the measure's real length.

    Args:
        score: The assembled score, with any number of parts.
        flagged: The notes and rests the review flags; none if left out.

    Returns:
        The measure count and the compared parts, in score order.
    """
    elements_flagged: FlaggedElements = {} if flagged is None else flagged
    compared_parts = tuple(
        _compared_part_from_part(part=part, flagged=elements_flagged) for part in score.parts
    )
    measure_count = len(score.parts[0].measures)
    return ComparedScore(measure_count=measure_count, parts=compared_parts)


def _compared_part_from_part(*, part: Part, flagged: FlaggedElements) -> ComparedPart:
    voice_lines = tuple(
        _compared_voice_line_from_timed_line(timed_line=timed_line, flagged=flagged)
        for timed_line in timed_events(part)
    )
    staff_numbers = {voice.staff_number for measure in part.measures for voice in measure.voices}
    return ComparedPart(
        name=part.name,
        voice_lines=voice_lines,
        marks=compared_marks_of_part(part),
        staff_count=len(staff_numbers),
        is_split_half=part.shares_staff_with is not None,
    )


def _compared_voice_line_from_timed_line(
    *, timed_line: TimedVoiceLine, flagged: FlaggedElements
) -> ComparedVoiceLine:
    compared_measures = tuple(
        _compared_voice_in_measure(voice_in_measure=voice_in_measure, flagged=flagged)
        for voice_in_measure in timed_line.measures
    )
    return ComparedVoiceLine(voice_number=timed_line.voice_number, measures=compared_measures)


def _compared_voice_in_measure(
    *, voice_in_measure: TimedVoiceInMeasure, flagged: FlaggedElements
) -> ComparedVoiceInMeasure:
    events = tuple(
        _compared_event_from_timed_event(timed_event=timed, flagged=flagged)
        for timed in voice_in_measure.events
    )
    return ComparedVoiceInMeasure(measure_index=voice_in_measure.measure_index, events=events)


def _compared_event_from_timed_event(
    *, timed_event: TimedEvent, flagged: FlaggedElements
) -> ComparedEvent:
    event = timed_event.event
    flagged_by = frozenset(
        source
        for note_or_rest in notes_and_rests_of_event(event)
        for source in flagged.get(note_or_rest.element_id, frozenset())
    )
    match event:
        case Note():
            return ComparedEvent(
                kind=ComparedEventKind.NOTE,
                pitch=event.pitch,
                length=timed_event.length,
                flagged_by=flagged_by,
            )
        case Rest():
            return ComparedEvent(
                kind=ComparedEventKind.REST,
                pitch=None,
                length=timed_event.length,
                flagged_by=flagged_by,
            )
        case Chord():
            return ComparedEvent(
                kind=ComparedEventKind.CHORD,
                pitch=None,
                length=timed_event.length,
                chord_pitches=frozenset(note.pitch for note in event.notes),
                flagged_by=flagged_by,
            )
        case _:
            assert_never(event)


def compare_scores(*, transcribed: ComparedScore, answer_key: ComparedScore) -> ScoreComparison:
    """Compare a transcribed score with its answer key.

    Parts are paired by their place in score order, and within a part pair voice lines by
    voice number. A part or line without a partner counts fully as insertions (only
    transcribed) or deletions (only in the answer key). Each line pair is aligned with an edit
    distance, see `app.domain.comparison.sequence_alignment`. Two events are equal when kind, pitch
    and length match.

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
        part_comparisons=part_comparisons,
        measure_count_difference=transcribed.measure_count - answer_key.measure_count,
    )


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
    alignments = [align_sequences(voice_line_pair) for voice_line_pair in voice_line_pairs]
    aligned_pairs = [pair for alignment in alignments for pair in alignment.aligned_pairs]
    aligned_note_pairs = [pair for pair in aligned_pairs if _are_both_sounding(pair)]
    event_counts = EventCounts(
        edit_distance=sum(alignment.edit_distance for alignment in alignments),
        answer_key_event_count=sum(len(pair.answer_key) for pair in voice_line_pairs),
        aligned_pair_count=len(aligned_pairs),
        equal_length_count=sum(1 for pair in aligned_pairs if _have_equal_lengths(pair)),
        aligned_note_pair_count=len(aligned_note_pairs),
        equal_pitch_count=sum(1 for pair in aligned_note_pairs if _have_equal_pitches(pair)),
    )
    read_events = tuple(event for pair in voice_line_pairs for event in pair.transcribed)
    right_events = tuple(
        pair.transcribed for pair in aligned_pairs if pair.transcribed == pair.answer_key
    )
    # The note head check only judges pitch, so a wrong length is not its miss or its hit.
    right_pitch_events = tuple(
        pair.transcribed for pair in aligned_pairs if _have_equal_heads(pair)
    )
    flag_score = FlagScore(
        all_checks=_flag_counts(
            read_events=read_events, right_events=right_events, sources=frozenset(FlagSource)
        ),
        note_head_check=_flag_counts(
            read_events=read_events,
            right_events=right_pitch_events,
            sources=frozenset({FlagSource.NOTE_HEAD_CHECK}),
        ),
        part_sheet_check=_flag_counts(
            read_events=read_events,
            right_events=right_events,
            sources=frozenset({FlagSource.PART_SHEET}),
        ),
    )
    return PartComparison(
        flag_score=flag_score,
        part_number=part_number,
        transcribed_part_name=None if transcribed is None else transcribed.name,
        answer_key_part_name=None if answer_key is None else answer_key.name,
        event_counts=event_counts,
        mark_counts=count_marks(
            transcribed=_marks_or_none(transcribed), answer_key=_marks_or_none(answer_key)
        ),
    )


def _flag_counts(
    *,
    read_events: tuple[ComparedEvent, ...],
    right_events: tuple[ComparedEvent, ...],
    sources: frozenset[FlagSource],
) -> FlagCounts:
    """Count the read events that are wrong and that one of `sources` flags."""
    flagged_count = sum(1 for event in read_events if event.flagged_by & sources)
    flagged_right_count = sum(1 for event in right_events if event.flagged_by & sources)
    return FlagCounts(
        read_event_count=len(read_events),
        wrong_event_count=len(read_events) - len(right_events),
        flagged_event_count=flagged_count,
        flagged_wrong_event_count=flagged_count - flagged_right_count,
    )


def _have_equal_heads(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    """Whether both are of one kind and, if they sound, have the same pitch."""
    return aligned_pair.transcribed.kind == aligned_pair.answer_key.kind and _have_equal_pitches(
        aligned_pair
    )


def _marks_or_none(part: ComparedPart | None) -> tuple[ComparedMark, ...]:
    if part is None:
        return ()
    return part.marks


def _voice_lines_or_none(part: ComparedPart | None) -> tuple[ComparedVoiceLine, ...]:
    if part is None:
        return ()
    return part.voice_lines


def _voice_line_pairs(
    *,
    transcribed_lines: tuple[ComparedVoiceLine, ...],
    answer_key_lines: tuple[ComparedVoiceLine, ...],
) -> list[SequencePair[ComparedEvent]]:
    """Pair the voice lines of one part position by voice number, in voice number order.

    A side without the line gets no events.
    """
    transcribed_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in transcribed_lines
    }
    answer_key_events_by_voice = {
        voice_line.voice_number: voice_line.events() for voice_line in answer_key_lines
    }
    all_voice_numbers = transcribed_events_by_voice.keys() | answer_key_events_by_voice.keys()
    return [
        SequencePair(
            transcribed=transcribed_events_by_voice.get(voice_number, ()),
            answer_key=answer_key_events_by_voice.get(voice_number, ()),
        )
        for voice_number in sorted(all_voice_numbers)
    ]


def _are_both_sounding(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    """Whether both events sound: a chord counts as notes for the pitch accuracy."""
    return (
        aligned_pair.transcribed.kind != ComparedEventKind.REST
        and aligned_pair.answer_key.kind != ComparedEventKind.REST
    )


def _have_equal_lengths(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    return aligned_pair.transcribed.length == aligned_pair.answer_key.length


def _have_equal_pitches(aligned_pair: AlignedPair[ComparedEvent]) -> bool:
    transcribed, answer_key = aligned_pair.transcribed, aligned_pair.answer_key
    return (
        transcribed.pitch == answer_key.pitch
        and transcribed.chord_pitches == answer_key.chord_pitches
    )
