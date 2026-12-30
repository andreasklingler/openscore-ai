"""Which bars a check or comparison of the user's selection is about."""

from dataclasses import dataclass, replace
from itertools import chain

from app.domain.proposals.proposal import Proposal
from app.domain.review.ai_solving.doubts import doubtful_bars, note_doubts
from app.domain.review.ai_solving.resolutions import DoubtfulBar
from app.domain.review.harmony.harmony_check import find_harmony_findings
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.score.basics.element_id import ElementId, measure_and_voice_of
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class BarSelection:
    """The bars the user selected.

    Attributes:
        measure_indices: The bars, counted from 0.
        part_ids: The parts the selection is limited to; empty means all of them.
    """

    measure_indices: frozenset[int]
    part_ids: frozenset[ElementId]


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectionToCheck:
    """A score, what its checks say about it, and the bars to look at."""

    score: Score
    open_issues: tuple[ReviewIssue, ...]
    selection: BarSelection


def doubtful_bars_in_selection(to_check: SelectionToCheck) -> tuple[DoubtfulBar, ...]:
    """The selected bars with a doubt in a selected part, each with only those doubts."""
    score = to_check.score
    bars = doubtful_bars(
        score=score, issues=to_check.open_issues, findings=find_harmony_findings(score)
    )
    return _narrowed_to_selection(bars=bars, to_check=to_check)


def differing_bars_in_selection(to_check: SelectionToCheck) -> tuple[DoubtfulBar, ...]:
    """The selected bars in which a part sheet differs, each with only those differences.

    The open issues have to be the differences to the sheet; harmony plays no part.
    """
    bars = doubtful_bars(score=to_check.score, issues=to_check.open_issues, findings=())
    return _narrowed_to_selection(bars=bars, to_check=to_check)


def _narrowed_to_selection(
    *, bars: tuple[DoubtfulBar, ...], to_check: SelectionToCheck
) -> tuple[DoubtfulBar, ...]:
    """The bars inside the selection, each with only the doubts in a selected part."""
    score = to_check.score
    selection = to_check.selection
    element_ids = _element_ids_of_parts(score=score, part_ids=selection.part_ids)
    selected_bars: list[DoubtfulBar] = []
    for bar in bars:
        is_selected_bar = bar.measure_index in selection.measure_indices
        doubts = [doubt for doubt in bar.doubts if doubt.element_id in element_ids]
        if is_selected_bar and doubts:
            numbered = tuple(
                replace(doubt, number=number) for number, doubt in enumerate(doubts, start=1)
            )
            selected_bars.append(replace(bar, doubts=numbered))
    return tuple(selected_bars)


def told_bars_in_selection(to_check: SelectionToCheck) -> tuple[DoubtfulBar, ...]:
    """The selected bars with notes of a selected part, each note asked about.

    What the user says can show a mistake no check found.
    """
    score = to_check.score
    selection = to_check.selection
    bars = note_doubts(
        score=score,
        element_ids=_element_ids_of_parts(score=score, part_ids=selection.part_ids),
        description="Check this note against what the user says.",
    )
    return tuple(bar for bar in bars if bar.measure_index in selection.measure_indices)


def proposals_within(
    *, to_check: SelectionToCheck, proposals: tuple[Proposal, ...]
) -> tuple[Proposal, ...]:
    """The proposals for selected bars of selected parts.

    Asking about changed bars once more can lead the AI beyond the selection.
    """
    selection = to_check.selection
    selected_measure_ids = _selected_measure_ids(score=to_check.score, selection=selection)
    return tuple(
        proposal
        for proposal in proposals
        if measure_and_voice_of(proposal.voice_id)[0] in selected_measure_ids
    )


def _selected_measure_ids(*, score: Score, selection: BarSelection) -> set[ElementId]:
    """The ids of the selected bars of the chosen parts."""
    element_ids = _element_ids_of_parts(score=score, part_ids=selection.part_ids)
    measure_ids: set[ElementId] = set()
    for part in score.parts:
        for measure in part.measures:
            is_selected_bar = measure.index in selection.measure_indices
            is_selected_part = measure.element_id in element_ids
            if is_selected_bar and is_selected_part:
                measure_ids.add(measure.element_id)
    return measure_ids


def selected_parts(*, score: Score, part_ids: frozenset[ElementId]) -> tuple[Part, ...]:
    """The chosen parts; choosing none means all of them."""
    if part_ids:
        return tuple(part for part in score.parts if part.element_id in part_ids)
    return score.parts


def _element_ids_of_parts(*, score: Score, part_ids: frozenset[ElementId]) -> set[ElementId]:
    """The ids of the bars, notes and rests of the chosen parts."""
    parts = selected_parts(score=score, part_ids=part_ids)
    return set(chain.from_iterable(map(_element_ids_of_part, parts)))


def _element_ids_of_part(part: Part) -> list[ElementId]:
    element_ids: list[ElementId] = []
    for measure in part.measures:
        element_ids.append(measure.element_id)
        element_ids.extend(element.element_id for element in notes_and_rests_of_measure(measure))
    return element_ids
