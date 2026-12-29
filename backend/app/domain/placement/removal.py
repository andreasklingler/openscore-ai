"""Take a merged scan out of the score again.

Whatever still is as the merge left it becomes what it was before. What changed since, by the
user or by a later scan, stays.
"""

from dataclasses import dataclass, replace

from app.domain.placement.bar_columns import BarColumn, bar_columns, score_with_columns
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score, events_now_and_as_read


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoresAroundMerge:
    """The saved versions a removal works with."""

    current: Score
    before: Score
    """The version the scan was added to, with every scan removed since taken out of it.

    Without that, a later scan's removal would bring back what a removed earlier one said.
    """
    after: Score
    """The version adding it made."""

    # Known limit: with three or more scans removed out of order, where one had removed the
    # bar next to another's, restored bars can end up in the wrong order.


def score_without_scan(scores: ScoresAroundMerge) -> Score:
    """The current score without what the merge changed.

    A bar the merge replaced gets back its voices that did not change since. A bar it added
    goes, unless it changed since. A bar it removed comes back.
    """
    before = _columns_by_id(scores.before)
    after = _columns_by_id(scores.after)
    columns: list[BarColumn] = []
    for column in bar_columns(scores.current):
        bar_id = column[0].element_id
        if bar_id not in after:
            columns.append(column)
        elif bar_id in before:
            columns.append(_restored(column=column, before=before[bar_id], after=after[bar_id]))
        else:
            columns.extend(_kept_if_changed(column=column, added=after[bar_id]))
    columns = _with_removed_bars(columns=columns, before=scores.before, after_ids=frozenset(after))
    restored = score_with_columns(score=scores.current, columns=columns)
    parts = tuple(
        _with_earlier_marks(part=part, before=before_part)
        for part, before_part in zip(restored.parts, scores.before.parts, strict=True)
    )
    return replace(restored, parts=parts)


def _columns_by_id(score: Score) -> dict[ElementId, BarColumn]:
    """The bars by the id of their bar in the first part."""
    return {column[0].element_id: column for column in bar_columns(score)}


def _kept_if_changed(*, column: BarColumn, added: BarColumn) -> list[BarColumn]:
    """A bar the merge added goes, unless it changed since."""
    is_as_added = all(
        current.voices == new.voices for current, new in zip(column, added, strict=True)
    )
    return [] if is_as_added else [column]


def _restored(*, column: BarColumn, before: BarColumn, after: BarColumn) -> BarColumn:
    return tuple(
        _restored_measure(current=current, before=before_measure, after=after_measure)
        for current, before_measure, after_measure in zip(column, before, after, strict=True)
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


def _with_removed_bars(
    *, columns: list[BarColumn], before: Score, after_ids: frozenset[ElementId]
) -> list[BarColumn]:
    """The bars with those the merge removed, each behind the closest bar that was before it."""
    with_removed = list(columns)
    present_ids = {column[0].element_id for column in columns}
    previous_id: ElementId | None = None
    for column in bar_columns(before):
        bar_id = column[0].element_id
        # The removal of an earlier scan may have brought the bar back already.
        is_missing = bar_id not in after_ids and bar_id not in present_ids
        if is_missing:
            with_removed.insert(_place_after(columns=with_removed, bar_id=previous_id), column)
        # A later scan may have removed this bar; then the one before it stays the closest.
        if is_missing or bar_id in present_ids:
            previous_id = bar_id
    return with_removed


def _place_after(*, columns: list[BarColumn], bar_id: ElementId | None) -> int:
    """The place behind the bar; the start if there is no such bar."""
    for index, column in enumerate(columns):
        if column[0].element_id == bar_id:
            return index + 1
    return 0


def _with_earlier_marks(*, part: Part, before: Part) -> Part:
    """Bring back the slurs and hairpins, paired or not, whose notes are there again."""
    present_ids = _note_and_rest_ids(part)
    spanners = list(part.spanners)
    for spanner in before.spanners:
        has_both_ends = {spanner.start_element_id, spanner.end_element_id} <= present_ids
        if has_both_ends and spanner not in spanners:
            spanners.append(spanner)
    unpaired_ends = list(part.unpaired_spanner_ends)
    for unpaired_end in before.unpaired_spanner_ends:
        if unpaired_end.element_id in present_ids and unpaired_end not in unpaired_ends:
            unpaired_ends.append(unpaired_end)
    return replace(part, spanners=tuple(spanners), unpaired_spanner_ends=tuple(unpaired_ends))


def _note_and_rest_ids(part: Part) -> set[ElementId]:
    """The ids a slur or hairpin of the part can end on."""
    element_ids: set[ElementId] = set()
    for event in events_now_and_as_read(part.measures):
        element_ids.update(element.element_id for element in notes_and_rests_of_event(event))
    return element_ids
