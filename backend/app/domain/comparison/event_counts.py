"""The numbers of a comparison: how many events were right, per part and in total."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.domain.comparison.flags import NO_FLAG_SCORE, FlagScore, sum_flag_scores
from app.domain.comparison.mark_comparison import MarkCounts, sum_mark_counts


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
