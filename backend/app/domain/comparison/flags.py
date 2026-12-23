"""Counts of how well the review flags the wrong notes of a reading (the flag score).

Pure data: which events are flagged comes from `flagged_elements`, and they are counted while
two scores are compared (docs/spec/modules/evaluation.md#flag-score).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class FlagSource(StrEnum):
    """Which part of the review raised a flag."""

    RULE_CHECK = "rule_check"
    NOTE_HEAD_CHECK = "note_head_check"
    PART_SHEET = "part_sheet"


@dataclass(frozen=True, slots=True, kw_only=True)
class FlagCounts:
    """The events of a reading, counted by whether they are wrong and whether they are flagged.

    An event is wrong when it is not exactly matched by an answer-key event: kind, pitch or
    length differ, or the answer key has nothing there. An event of the answer key that was not
    read at all cannot be flagged and is not counted here.

    Attributes:
        read_event_count: Notes, rests and chords that were read.
        wrong_event_count: Those of them that are wrong.
        flagged_event_count: Those of them that are flagged, wrong or not.
        flagged_wrong_event_count: Those of them that are wrong and flagged.
    """

    read_event_count: int = 0
    wrong_event_count: int = 0
    flagged_event_count: int = 0
    flagged_wrong_event_count: int = 0

    def flagged_wrong_rate(self) -> float | None:
        """Share of the wrong events that are flagged; `None` without wrong events."""
        if self.wrong_event_count == 0:
            return None
        return self.flagged_wrong_event_count / self.wrong_event_count

    def false_flag_count(self) -> int:
        """Flagged events that are right."""
        return self.flagged_event_count - self.flagged_wrong_event_count

    def false_flag_rate(self) -> float | None:
        """Share of the flagged events that are right; `None` without flagged events."""
        if self.flagged_event_count == 0:
            return None
        return self.false_flag_count() / self.flagged_event_count


@dataclass(frozen=True, slots=True, kw_only=True)
class FlagScore:
    """The flag counts of the whole review, and of the note head check alone.

    Attributes:
        all_checks: Counting an event as flagged if any check flagged it.
        note_head_check: Counting only the flags of the note head check.
        part_sheet_check: Counting only the flags from comparing with part sheets.
    """

    all_checks: FlagCounts = FlagCounts()
    note_head_check: FlagCounts = FlagCounts()
    part_sheet_check: FlagCounts = FlagCounts()


NO_FLAG_SCORE = FlagScore()
"""The flag score of comparing nothing."""


def sum_flag_counts(flag_counts: Iterable[FlagCounts]) -> FlagCounts:
    """Pool flag counts, e.g. of all parts of a sheet or of all sheets of a run."""
    total = FlagCounts()
    for counts in flag_counts:
        total = FlagCounts(
            read_event_count=total.read_event_count + counts.read_event_count,
            wrong_event_count=total.wrong_event_count + counts.wrong_event_count,
            flagged_event_count=total.flagged_event_count + counts.flagged_event_count,
            flagged_wrong_event_count=(
                total.flagged_wrong_event_count + counts.flagged_wrong_event_count
            ),
        )
    return total


def sum_flag_scores(flag_scores: Iterable[FlagScore]) -> FlagScore:
    """Pool flag scores, the whole review and the note head check each on their own."""
    scores = tuple(flag_scores)
    return FlagScore(
        all_checks=sum_flag_counts(score.all_checks for score in scores),
        note_head_check=sum_flag_counts(score.note_head_check for score in scores),
        part_sheet_check=sum_flag_counts(score.part_sheet_check for score in scores),
    )
