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
from app.domain.placement.new_bars import (
    NewPlace,
    added_provenance,
    added_spanners,
    added_voices,
)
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
        corrected_voice_ids: Bars of one voice the user corrected.
    """

    scan_score: Score
    placements: tuple[PagePlacement, ...]
    job_page_count: int
    corrected_voice_ids: frozenset[VoiceId]


def merged_score(*, score: Score, request: MergeRequest) -> Score:
    """The score with the scan's pages added.

    Raises:
        MergePlacementError: If the scan lacks a part, or places overlap or lie outside the
            score.
    """
    _require_possible_request(score=score, request=request)
    merge = _Merge(score=score, request=request)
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
        columns.extend(merge.add_page(placement=placement, replaced=replaced))
        next_index = end_index
    columns.extend(old_columns[next_index:])
    merged = score_with_columns(score=score, columns=columns)
    # Last, because only now all pages have told the new ids of their notes.
    return merge.with_added_spanners(merged)


def _require_possible_request(*, score: Score, request: MergeRequest) -> None:
    """Refuse what no place in the score could make right."""
    if len(request.scan_score.parts) != len(score.parts):
        message = "Only a scan with all parts of the score can be added to it."
        raise MergePlacementError(message=message)
    page_numbers = [placement.page_number for placement in request.placements]
    if len(set(page_numbers)) != len(page_numbers):
        message = "A page can only be added at one place."
        raise MergePlacementError(message=message)
    if any(placement.replaced_bar_count < 0 for placement in request.placements):
        message = "A page cannot replace less than no bars."
        raise MergePlacementError(message=message)


def _place_in_score(placement: PagePlacement) -> tuple[int, bool, int]:
    return (
        placement.first_bar_index,
        placement.replaced_bar_count > 0,
        placement.page_number,
    )


class _Merge:
    """Builds the bars of one page after the other and remembers the new ids of their notes."""

    def __init__(self, *, score: Score, request: MergeRequest) -> None:
        self._request = request
        self._part_ids = tuple(part.element_id for part in score.parts)
        self._new_ids: dict[ElementId, ElementId] = {}

    def add_page(
        self, *, placement: PagePlacement, replaced: Sequence[BarColumn]
    ) -> list[BarColumn]:
        """The page's bars take the place of the old ones one for one.

        Bars the page has more are added; old bars it lacks go, unless the user corrected them.
        """
        job_page_number = self._request.job_page_count + placement.page_number
        page_columns = self._scan_columns_of_page(placement.page_number)
        columns: list[BarColumn] = []
        for position, (old_column, scan_column) in enumerate(
            zip_longest(replaced, page_columns), start=1
        ):
            if scan_column is None:
                columns.extend(self._kept_if_corrected(old_column))
            elif old_column is None:
                new_column = self._add_new_column(
                    scan_column=scan_column, job_page_number=job_page_number, position=position
                )
                columns.append(new_column)
            else:
                replaced_column = self._add_replaced_column(
                    old_column=old_column,
                    scan_column=scan_column,
                    job_page_number=job_page_number,
                )
                columns.append(replaced_column)
        return columns

    def with_added_spanners(self, score: Score) -> Score:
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

    def _scan_columns_of_page(self, page_number: int) -> list[BarColumn]:
        page_columns = [
            column
            for column in bar_columns(self._request.scan_score)
            if column[0].provenance.page_number == page_number
        ]
        if not page_columns:
            message = f"The scan has no bars on page {page_number}."
            raise MergePlacementError(message=message)
        return page_columns

    def _kept_if_corrected(self, old_column: BarColumn) -> list[BarColumn]:
        is_corrected = any(self._corrected_voices(measure) for measure in old_column)
        return [old_column] if is_corrected else []

    def _add_new_column(
        self, *, scan_column: BarColumn, job_page_number: int, position: int
    ) -> BarColumn:
        measures: list[Measure] = []
        for part_id, scan_measure in zip(self._part_ids, scan_column, strict=True):
            place = NewPlace(
                measure_id=element_id_from_text(f"{part_id}-pg{job_page_number}-m{position}"),
                job_page_number=job_page_number,
                source_number=scan_measure.provenance.source_number,
            )
            added = added_voices(voices=scan_measure.voices, place=place)
            self._new_ids.update(added.new_ids)
            provenance = added_provenance(
                scan_provenance=scan_measure.provenance, job_page_number=job_page_number
            )
            measure = replace(
                scan_measure,
                element_id=place.measure_id,
                voices=added.voices,
                provenance=provenance,
            )
            measures.append(measure)
        return tuple(measures)

    def _add_replaced_column(
        self, *, old_column: BarColumn, scan_column: BarColumn, job_page_number: int
    ) -> BarColumn:
        """The old bars with the scan's notes; signatures and signs stay as they were."""
        measures: list[Measure] = []
        for old_measure, scan_measure in zip(old_column, scan_column, strict=True):
            place = NewPlace(
                measure_id=old_measure.element_id,
                job_page_number=job_page_number,
                source_number=scan_measure.provenance.source_number,
            )
            voices = self._add_voices_to(old=old_measure, scan=scan_measure, place=place)
            provenance = added_provenance(
                scan_provenance=scan_measure.provenance, job_page_number=job_page_number
            )
            measures.append(replace(old_measure, voices=voices, provenance=provenance))
        return tuple(measures)

    def _add_voices_to(self, *, old: Measure, scan: Measure, place: NewPlace) -> tuple[Voice, ...]:
        """Every voice the user corrected stays; every other voice is what the scan says."""
        corrected = {voice.voice_number: voice for voice in self._corrected_voices(old)}
        scan_voices = tuple(voice for voice in scan.voices if voice.voice_number not in corrected)
        added = added_voices(voices=scan_voices, place=place)
        self._new_ids.update(added.new_ids)
        voices_by_number = {voice.voice_number: voice for voice in added.voices} | corrected
        return tuple(voices_by_number[number] for number in sorted(voices_by_number))

    def _corrected_voices(self, measure: Measure) -> list[Voice]:
        corrected: list[Voice] = []
        for voice in measure.voices:
            voice_id = voice_id_of_bar(
                measure_id=measure.element_id, voice_number=voice.voice_number
            )
            if voice_id in self._request.corrected_voice_ids:
                corrected.append(voice)
        return corrected
