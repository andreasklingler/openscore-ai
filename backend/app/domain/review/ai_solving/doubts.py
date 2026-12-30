"""Collect what to ask the AI: the open review issues and harmony findings, bar by bar."""

from collections import defaultdict
from dataclasses import dataclass

from app.domain.review.ai_solving.resolutions import Doubt, DoubtfulBar
from app.domain.review.comparisons.twin_check import TWIN_PASSAGE_CHECK_NAME
from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.model.edits.note_edit_types import RemoveTie, ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.review_issue import (
    MARK_CHECK_NAMES,
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import ALLOWED_OCTAVES, Pitch, Step
from app.domain.score.model.events import Note, Rest
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.domain.score.views.effective_signatures import effective_signatures

_STEPS = tuple(Step)
_STEPS_IN_ORDER_OF_SHARPS = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)

_FINDING_DESCRIPTIONS = {
    HarmonyFindingKind.OUTSIDE_CHORD: "does not fit the chord of the other parts",
    HarmonyFindingKind.DOUBLING_DIFFERS: "differs from a part it otherwise doubles",
    HarmonyFindingKind.OUTSIDE_KEY: "is outside the key and no other part has it",
    HarmonyFindingKind.UNUSUAL_LEAP: "is reached by an unusual leap",
    HarmonyFindingKind.AUGMENTED_INTERVAL: "is reached by an augmented interval",
    HarmonyFindingKind.STICKS_OUT: "jumps out of its line, where a note one step nearer also fits",
    HarmonyFindingKind.FIGURE_DIFFERS: "differs from another bar that otherwise repeats this one",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class _ElementPlace:
    """Where an element is, and what its neighbours would be."""

    measure_index: int
    neighbour_pitches: tuple[Pitch, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _LocatedDoubt:
    """A doubt before it is numbered within its bar."""

    measure_index: int
    element_id: ElementId
    description: str
    issue: ReviewIssue | None
    fixes: tuple[SuggestedFix, ...]
    neighbour_pitches: tuple[Pitch, ...]


def doubtful_bars(
    *, score: Score, issues: tuple[ReviewIssue, ...], findings: tuple[HarmonyFinding, ...]
) -> tuple[DoubtfulBar, ...]:
    """Group the doubts by bar, in bar order.

    Args:
        score: The score the issues and findings are about.
        issues: The open issues. Only those about one note, rest or bar can be judged, and
            only fixes that stay within that bar are offered.
        findings: The harmony findings. One about a note that has an issue adds nothing.
    """
    places = _element_places(score)
    located = [
        *_issue_doubts(issues=issues, places=places),
        *_harmony_doubts(issues=issues, findings=findings, places=places),
    ]
    return _grouped_by_bar(located)


def note_doubts(
    *, score: Score, element_ids: set[ElementId], description: str
) -> tuple[DoubtfulBar, ...]:
    """Ask about every one of these notes, whether or not a check doubts it.

    Rests and bars among the ids are left out: they have no pitch to judge.
    """
    located: list[_LocatedDoubt] = []
    for element_id, place in _element_places(score).items():
        is_asked_about = element_id in element_ids
        # Only notes have neighbouring pitches.
        has_pitch = bool(place.neighbour_pitches)
        if is_asked_about and has_pitch:
            located.append(
                _LocatedDoubt(
                    measure_index=place.measure_index,
                    element_id=element_id,
                    description=description,
                    issue=None,
                    fixes=(),
                    neighbour_pitches=place.neighbour_pitches,
                )
            )
    return _grouped_by_bar(located)


def _grouped_by_bar(located: list[_LocatedDoubt]) -> tuple[DoubtfulBar, ...]:
    """The doubts bar by bar, in bar order, numbered within their bar."""
    doubts_by_bar: defaultdict[int, list[_LocatedDoubt]] = defaultdict(list)
    for doubt in located:
        doubts_by_bar[doubt.measure_index].append(doubt)
    return tuple(
        DoubtfulBar(
            measure_index=measure_index,
            doubts=tuple(
                Doubt(
                    number=number,
                    element_id=doubt.element_id,
                    description=doubt.description,
                    issue=doubt.issue,
                    fixes=doubt.fixes,
                    neighbour_pitches=doubt.neighbour_pitches,
                )
                for number, doubt in enumerate(doubts_by_bar[measure_index], start=1)
            ),
        )
        for measure_index in sorted(doubts_by_bar)
    )


def can_be_judged(issue: ReviewIssue) -> bool:
    """Whether the issue is an open case about one note, rest or bar that the AI may settle.

    A note that differs from its twin passage stays with the user: the AI alone is no proof.
    So do words and marks: the AI is asked about notes only.
    """
    if issue.check_name == TWIN_PASSAGE_CHECK_NAME or issue.check_name in MARK_CHECK_NAMES:
        return False
    return _is_open_element_case(issue)


def _is_open_element_case(issue: ReviewIssue) -> bool:
    is_about_an_element = issue.level in (IssueLevel.ELEMENT, IssueLevel.MEASURE)
    return is_about_an_element and not issue.is_handled_automatically


def _issue_doubts(
    *, issues: tuple[ReviewIssue, ...], places: dict[ElementId, _ElementPlace]
) -> list[_LocatedDoubt]:
    doubts = (_issue_doubt(issue=issue, places=places) for issue in issues)
    return [doubt for doubt in doubts if doubt is not None]


def _issue_doubt(
    *, issue: ReviewIssue, places: dict[ElementId, _ElementPlace]
) -> _LocatedDoubt | None:
    """The AI is asked about an issue only if it may choose every fix the issue offers.

    Where it could not choose a fix, "as read" must not close the case either.
    """
    if not can_be_judged(issue) or issue.target_id is None:
        return None
    place = places.get(issue.target_id)
    if place is None:
        return None
    fixes = issue.offered_fixes()
    can_choose_every_fix = all(
        _stays_within_bar(fix=fix, measure_index=place.measure_index, places=places)
        for fix in fixes
    )
    if can_choose_every_fix:
        return _LocatedDoubt(
            measure_index=place.measure_index,
            element_id=issue.target_id,
            description=issue.message,
            issue=issue,
            fixes=fixes,
            neighbour_pitches=place.neighbour_pitches,
        )
    return None


def _harmony_doubts(
    *,
    issues: tuple[ReviewIssue, ...],
    findings: tuple[HarmonyFinding, ...],
    places: dict[ElementId, _ElementPlace],
) -> list[_LocatedDoubt]:
    """A harmony finding is its own question, unless a case is already open about that note."""
    described_by_element: defaultdict[ElementId, list[str]] = defaultdict(list)
    for finding in findings:
        described_by_element[finding.element_id].append(_FINDING_DESCRIPTIONS[finding.kind])
    # A case about words or marks asks nothing about the pitch.
    element_ids_with_issue = {
        issue.target_id
        for issue in issues
        if _is_open_element_case(issue) and issue.check_name not in MARK_CHECK_NAMES
    }
    doubts: list[_LocatedDoubt] = []
    for element_id, descriptions in described_by_element.items():
        has_issue = element_id in element_ids_with_issue
        place = places.get(element_id)
        if place is not None and not has_issue:
            doubts.append(
                _LocatedDoubt(
                    measure_index=place.measure_index,
                    element_id=element_id,
                    description=f"The note {' and '.join(descriptions)}.",
                    issue=None,
                    fixes=(),
                    neighbour_pitches=place.neighbour_pitches,
                )
            )
    return doubts


def _stays_within_bar(
    *, fix: SuggestedFix, measure_index: int, places: dict[ElementId, _ElementPlace]
) -> bool:
    """The AI may choose a fix that only changes or unties notes of the bar in doubt.

    Such edits keep the same notes: an accept applies to the stored score, which must have
    every element a later fix names.
    """
    return all(
        _keeps_the_notes(edit) and _is_in_bar(edit=edit, measure_index=measure_index, places=places)
        for edit in fix.edits
    )


def _keeps_the_notes(edit: ScoreEdit) -> bool:
    return isinstance(edit, ReplaceEvent | RemoveTie)


def _is_in_bar(
    *, edit: ScoreEdit, measure_index: int, places: dict[ElementId, _ElementPlace]
) -> bool:
    place = places.get(edit.element_id)
    return place is not None and place.measure_index == measure_index


def _element_places(score: Score) -> dict[ElementId, _ElementPlace]:
    places: dict[ElementId, _ElementPlace] = {}
    for part in score.parts:
        for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
            places[measure.element_id] = _ElementPlace(measure_index=measure.index)
            key_signature = signatures.key_signature
            fifths = 0 if key_signature is None else key_signature.fifths
            places.update(_note_places(measure=measure, fifths=fifths))
    return places


def _note_places(*, measure: Measure, fifths: int) -> dict[ElementId, _ElementPlace]:
    """The places of the notes and rests of one bar."""
    return {
        element.element_id: _element_place(element=element, measure=measure, fifths=fifths)
        for element in notes_and_rests_of_measure(measure)
    }


def _element_place(*, element: Note | Rest, measure: Measure, fifths: int) -> _ElementPlace:
    """A rest has no pitch, so it has no neighbouring pitches."""
    if isinstance(element, Rest):
        return _ElementPlace(measure_index=measure.index)
    neighbour_pitches = _neighbour_pitches(pitch=element.pitch, fifths=fifths)
    return _ElementPlace(measure_index=measure.index, neighbour_pitches=neighbour_pitches)


def _neighbour_pitches(*, pitch: Pitch, fifths: int) -> tuple[Pitch, ...]:
    """The notes one step up and down, as the key signature has them."""
    position = pitch.octave * len(_STEPS) + _STEPS.index(pitch.step)
    neighbours: list[Pitch] = []
    for neighbour_position in (position + 1, position - 1):
        octave, step_index = divmod(neighbour_position, len(_STEPS))
        if octave not in ALLOWED_OCTAVES:
            continue
        step = _STEPS[step_index]
        alteration = _alteration_in_key(step=step, fifths=fifths)
        neighbours.append(Pitch(step=step, alteration=alteration, octave=octave))
    return tuple(neighbours)


def _alteration_in_key(*, step: Step, fifths: int) -> int:
    place_in_order = _STEPS_IN_ORDER_OF_SHARPS.index(step)
    return (fifths - place_in_order + len(_STEPS) - 1) // len(_STEPS)
