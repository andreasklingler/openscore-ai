"""Take a merged scan out of the score again.

Whatever still is as the merge left it becomes what it was before. What changed since, by the
user or by a later scan, stays.
"""

from dataclasses import dataclass, replace

from app.domain.placement.bar_columns import BarColumn, bar_columns, score_with_columns
from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoresAroundMerge:
    """The saved versions a removal works with."""

    current: Score
    before: Score
    """The version the scan was added to."""
    after: Score
    """The version adding it made."""


def score_without_scan(scores: ScoresAroundMerge) -> Score:
    """The current score without what the merge changed."""
    before = _columns_by_id(scores.before)
    after = _columns_by_id(scores.after)
    columns: list[BarColumn] = []
    for column in bar_columns(scores.current):
        bar_id = column[0].element_id
        if bar_id not in after:
            columns.append(column)
        elif bar_id in before:
            columns.append(_restored(column=column, before=before[bar_id], after=after[bar_id]))
        elif not _is_as_added(column=column, after=after[bar_id]):
            columns.append(column)
    _put_back_removed_bars(columns=columns, before=scores.before, after_ids=frozenset(after))
    restored = score_with_columns(score=scores.current, columns=columns)
    parts = tuple(
        _with_earlier_spanners(part=part, earlier=earlier)
        for part, earlier in zip(restored.parts, scores.before.parts, strict=True)
    )
    return replace(restored, parts=parts)


def _columns_by_id(score: Score) -> dict[ElementId, BarColumn]:
    """The bars by the id of their bar in the first part."""
    return {column[0].element_id: column for column in bar_columns(score)}


def _is_as_added(*, column: BarColumn, after: BarColumn) -> bool:
    return all(current.voices == added.voices for current, added in zip(column, after, strict=True))


def _restored(*, column: BarColumn, before: BarColumn, after: BarColumn) -> BarColumn:
    return tuple(
        _restored_measure(current=current, before=earlier, after=merged)
        for current, earlier, merged in zip(column, before, after, strict=True)
    )


def _restored_measure(*, current: Measure, before: Measure, after: Measure) -> Measure:
    """Voice by voice: one that is as the merge left it gets back what it said before."""
    voices_before = _voices_by_number(before)
    voices_after = _voices_by_number(after)
    voices_now = _voices_by_number(current)
    voices: list[Voice] = []
    for number in sorted({*voices_before, *voices_now}):
        voice_now = voices_now.get(number)
        is_as_merged = voice_now == voices_after.get(number)
        voice = voices_before.get(number) if is_as_merged else voice_now
        if voice is not None:
            voices.append(voice)
    is_all_restored = tuple(voices) == before.voices
    provenance = before.provenance if is_all_restored else current.provenance
    return replace(current, voices=tuple(voices), provenance=provenance)


def _voices_by_number(measure: Measure) -> dict[int, Voice]:
    return {voice.voice_number: voice for voice in measure.voices}


def _put_back_removed_bars(
    *, columns: list[BarColumn], before: Score, after_ids: frozenset[ElementId]
) -> None:
    """Insert the bars the merge removed after the bar that was before each of them."""
    previous_id: ElementId | None = None
    for column in bar_columns(before):
        bar_id = column[0].element_id
        if bar_id not in after_ids:
            columns.insert(_place_after(columns=columns, bar_id=previous_id), column)
        previous_id = bar_id


def _place_after(*, columns: list[BarColumn], bar_id: ElementId | None) -> int:
    """The place behind the bar; the start if there is no such bar."""
    for index, column in enumerate(columns):
        if column[0].element_id == bar_id:
            return index + 1
    return 0


def _with_earlier_spanners(*, part: Part, earlier: Part) -> Part:
    """Bring back the slurs and hairpins whose notes are there again."""
    present_ids = {
        element.element_id
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    }
    returned: list[Spanner] = []
    for spanner in earlier.spanners:
        has_both_ends = {spanner.start_element_id, spanner.end_element_id} <= present_ids
        if has_both_ends and spanner not in part.spanners:
            returned.append(spanner)
    return replace(part, spanners=(*part.spanners, *returned))
