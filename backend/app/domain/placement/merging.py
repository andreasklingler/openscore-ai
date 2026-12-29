"""Add the pages of a scan to the score, each where the user confirmed it goes.

A page replaces bars of the score, or adds bars between them. A voice the user corrected keeps
what it says. A scan that is one part's sheet is not merged: it is checked against the score
and fills in words as any part sheet does.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from http import HTTPStatus
from itertools import zip_longest

from app.domain.placement.bar_columns import BarColumn, bar_columns, score_with_columns
from app.domain.placement.new_bars import NewPlace, added_measure, added_spanners
from app.domain.score.basics.element_id import (
    ElementId,
    VoiceId,
    element_id_from_text,
    voice_id_of_bar,
)
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError


class MergePlacementError(OpenScoreError):
    """The confirmed places of the pages do not fit the score or the scan."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


@dataclass(frozen=True, slots=True, kw_only=True)
class PagePlacement:
    """Where the user confirmed that one page of a scan goes.

    Attributes:
        page_number: The page within the scan, from 1.
        first_bar_index: The score bar, from 0, that the page starts at, counted in the score
            before the scan is added.
        replaced_bar_count: How many bars of the score the page's bars stand for. 0 adds the
            page's bars before the first bar; the number of bars in the score adds them last.
    """

    page_number: int
    first_bar_index: int
    replaced_bar_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class MergeRequest:
    """What goes into the score and what has to stay.

    Attributes:
        scan_score: What was read from the scan; it has every part of the score, in order.
        placements: The pages to add; a page left out is skipped.
        job_page_count: The job's pages before the scan; its pages are numbered after them.
        locked_voice_ids: Bars of one voice the user corrected.
    """

    scan_score: Score
    placements: tuple[PagePlacement, ...]
    job_page_count: int
    locked_voice_ids: frozenset[VoiceId]


def merged_score(*, score: Score, request: MergeRequest) -> Score:
    """The score with the scan's pages added.

    Raises:
        MergePlacementError: If the scan lacks a part, or places overlap or lie outside the
            score.
    """
    if len(request.scan_score.parts) != len(score.parts):
        message = "Only a scan with all parts of the score can be added to it."
        raise MergePlacementError(message=message)
    merge = _Merge(request=request)
    old_columns = bar_columns(score)
    columns: list[BarColumn] = []
    next_index = 0
    # At one place, added bars come before those that replace the bars from there on.
    for placement in sorted(request.placements, key=_place_in_score):
        end_index = placement.first_bar_index + placement.replaced_bar_count
        if placement.first_bar_index < next_index or end_index > len(old_columns):
            message = f"Page {placement.page_number} does not fit at its place in the score."
            raise MergePlacementError(message=message)
        columns.extend(old_columns[next_index : placement.first_bar_index])
        replaced = old_columns[placement.first_bar_index : end_index]
        columns.extend(merge.columns_of_page(placement=placement, replaced=replaced))
        next_index = end_index
    columns.extend(old_columns[next_index:])
    merged = score_with_columns(score=score, columns=columns)
    return merge.with_spanners(merged)


def _place_in_score(placement: PagePlacement) -> tuple[int, bool, int]:
    return (
        placement.first_bar_index,
        placement.replaced_bar_count > 0,
        placement.page_number,
    )


class _Merge:
    """Builds the bars of one page after the other and remembers the new ids."""

    def __init__(self, *, request: MergeRequest) -> None:
        self._request = request
        self._new_ids: dict[ElementId, ElementId] = {}

    def columns_of_page(
        self, *, placement: PagePlacement, replaced: Sequence[BarColumn]
    ) -> list[BarColumn]:
        """The bars that stand where the page was placed."""
        job_page_number = self._request.job_page_count + placement.page_number
        page_columns = [
            column
            for column in bar_columns(self._request.scan_score)
            if column[0].provenance.page_number == placement.page_number
        ]
        if not page_columns:
            message = f"The scan has no bars on page {placement.page_number}."
            raise MergePlacementError(message=message)
        columns: list[BarColumn] = []
        for position, (old_column, scan_column) in enumerate(
            zip_longest(replaced, page_columns), start=1
        ):
            if scan_column is None:
                columns.extend(self._kept_if_corrected(old_column))
            elif old_column is None:
                columns.append(
                    self._new_column(
                        scan_column=scan_column, job_page_number=job_page_number, position=position
                    )
                )
            else:
                columns.append(
                    self._replaced_column(
                        old_column=old_column,
                        scan_column=scan_column,
                        job_page_number=job_page_number,
                    )
                )
        return columns

    def with_spanners(self, score: Score) -> Score:
        """The score with the scan's slurs and hairpins added."""
        parts = tuple(
            replace(
                part,
                spanners=(
                    *part.spanners,
                    *added_spanners(scan_part=scan_part, new_ids=self._new_ids),
                ),
            )
            for part, scan_part in zip(score.parts, self._request.scan_score.parts, strict=True)
        )
        return replace(score, parts=parts)

    def _kept_if_corrected(self, old_column: BarColumn) -> list[BarColumn]:
        """A bar the page no longer has goes, unless the user corrected a note in it."""
        is_corrected = any(self._locked_voices(measure) for measure in old_column)
        return [old_column] if is_corrected else []

    def _new_column(
        self, *, scan_column: BarColumn, job_page_number: int, position: int
    ) -> BarColumn:
        measures: list[Measure] = []
        for part_number, scan_measure in enumerate(scan_column, start=1):
            measure_id = element_id_from_text(f"P{part_number}-pg{job_page_number}-m{position}")
            place = NewPlace(measure_id=measure_id, job_page_number=job_page_number)
            added = added_measure(scan_measure=scan_measure, place=place)
            self._new_ids.update(added.new_ids)
            measures.append(added.measure)
        return tuple(measures)

    def _replaced_column(
        self, *, old_column: BarColumn, scan_column: BarColumn, job_page_number: int
    ) -> BarColumn:
        """The old bars with the scan's notes; signatures and signs stay as they were."""
        measures: list[Measure] = []
        for old_measure, scan_measure in zip(old_column, scan_column, strict=True):
            place = NewPlace(measure_id=old_measure.element_id, job_page_number=job_page_number)
            added = added_measure(scan_measure=scan_measure, place=place)
            self._new_ids.update(added.new_ids)
            measures.append(
                replace(
                    old_measure,
                    voices=self._voices_after(old=old_measure, new=added.measure),
                    provenance=added.measure.provenance,
                )
            )
        return tuple(measures)

    def _voices_after(self, *, old: Measure, new: Measure) -> tuple[Voice, ...]:
        """The scan's voices, but for those the user corrected."""
        locked_voices = self._locked_voices(old)
        locked_numbers = {voice.voice_number for voice in locked_voices}
        new_voices = [voice for voice in new.voices if voice.voice_number not in locked_numbers]
        return tuple(sorted((*locked_voices, *new_voices), key=lambda voice: voice.voice_number))

    def _locked_voices(self, measure: Measure) -> list[Voice]:
        return [
            voice
            for voice in measure.voices
            if voice_id_of_bar(measure_id=measure.element_id, voice_number=voice.voice_number)
            in self._request.locked_voice_ids
        ]
