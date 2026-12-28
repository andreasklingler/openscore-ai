"""Check changed bars again: a change can make a note clash that did not before.

There is one such second round, so the AI never goes back and forth. Its answers count only when
sure, and only touch changes that were made: what the first round left open stays as it is.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import chain

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.ai_solving.resolutions import Certainty, DoubtfulBar, Resolution, Verdict
from app.domain.review.harmony.findings import HarmonyFinding
from app.domain.review.harmony.harmony_check import find_harmony_findings
from app.domain.review.model.corrected_score import AutomaticCorrections
from app.domain.review.model.edits import RemoveTie, ReplaceEvent, ScoreEdit
from app.domain.score.basics.element_id import ElementId, event_id_of_element
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class SecondRound:
    """What is asked again after the first round's changes.

    Attributes:
        score: The score with those changes, which the questions are about.
        bars: The doubts of the changed bars; none if the changes clash with nothing.
    """

    score: Score
    bars: tuple[DoubtfulBar, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundResults:
    """What both rounds found.

    Attributes:
        score_as_read: The score before any of the AI's changes.
        score_after_first: The score with the first round's changes.
        first: What the first round settled and left to the user.
        second: The answers of the second round.
        sheet_source_number: The part sheet both rounds were about, if they were.
    """

    score_as_read: Score
    score_after_first: Score
    first: tuple[Resolution, ...]
    second: tuple[Verdict, ...]
    sheet_source_number: int | None = None


def second_round(*, score: Score, resolutions: tuple[Resolution, ...]) -> SecondRound:
    """Make the first round's changes and find what looks wrong in the changed bars.

    A changed note that looks wrong is asked about again, and so is another note of a changed
    bar that looked right before.
    """
    corrections = apply_ai_resolutions(
        score=score, resolutions=resolutions, user_changes=UserChanges()
    )
    findings = _findings_to_ask_about(score=score, corrections=corrections)
    return SecondRound(
        score=corrections.score,
        bars=doubtful_bars(score=corrections.score, issues=(), findings=findings),
    )


def _findings_to_ask_about(
    *, score: Score, corrections: AutomaticCorrections
) -> tuple[HarmonyFinding, ...]:
    """In the changed bars: findings the changes brought, and findings on changed notes."""
    changed_event_ids = corrections.changed_event_ids
    changed_measure_indexes = _measure_indexes(score=score, event_ids=changed_event_ids)
    findings_before = frozenset(find_harmony_findings(score))
    findings_in_changed_bars = [
        finding
        for finding in find_harmony_findings(corrections.score)
        if finding.measure_index in changed_measure_indexes
    ]
    return tuple(
        finding
        for finding in findings_in_changed_bars
        if finding not in findings_before
        or event_id_of_element(finding.element_id) in changed_event_ids
    )


def resolutions_after_second_round(results: RoundResults) -> tuple[Resolution, ...]:
    """Take the sure answers of the second round into what the first one settled.

    A change the first round made of a note is replaced; one that brings the note back to how
    it was read is dropped. A note the first round did not change gets a resolution of its own,
    unless a suggestion about it is still left to the user.
    """
    sure_answers = tuple(
        answer for answer in results.second if answer.certainty is Certainty.SURE and answer.edits
    )
    # By note, not by event: the notes of a chord are answered one by one.
    sure_edits = {edit.element_id: edit for answer in sure_answers for edit in answer.edits}
    notes_after_first = _notes(results.score_after_first)
    notes_as_read = _notes(results.score_as_read)
    changes = _SureChanges(
        edits=sure_edits,
        notes_after_first=notes_after_first,
        back_to_read=frozenset(
            element_id
            for element_id, edit in sure_edits.items()
            if _is_as_read(edit=edit, notes=notes_as_read)
        ),
    )
    reverted_events = _reverted_events(first=results.first, changes=changes)
    revised = [
        resolution
        if resolution.is_left_to_user
        else _revised(resolution=resolution, changes=changes, reverted_events=reverted_events)
        for resolution in results.first
    ]
    covered_events = _events_covered(
        first=results.first, changes=changes, reverted_events=reverted_events
    )
    added = [
        _new_resolution(answer=answer, sheet_source_number=results.sheet_source_number)
        for answer in sure_answers
        if event_id_of_element(answer.doubt.element_id) not in covered_events
    ]
    return (*revised, *added)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SureChanges:
    """The second round's sure answers, against what the first round made."""

    edits: dict[ElementId, ScoreEdit]
    notes_after_first: dict[ElementId, NoteReading]
    back_to_read: frozenset[ElementId]

    def was_made(self, edit: ScoreEdit) -> bool:
        return _is_made(edit=edit, notes=self.notes_after_first)

    def replaces(self, edit: ScoreEdit) -> bool:
        return edit.element_id in self.edits and self.was_made(edit)


def _events_covered(
    *, first: tuple[Resolution, ...], changes: _SureChanges, reverted_events: set[ElementId]
) -> set[ElementId]:
    """The notes the first round already speaks for, so they get no resolution of their own."""
    open_events = {
        event_id
        for resolution in first
        if resolution.is_left_to_user
        for event_id in _events_of(resolution)
    }
    replaced_events = {
        event_id_of_element(edit.element_id)
        for resolution in first
        if not resolution.is_left_to_user
        for edit in resolution.edits
        if changes.replaces(edit)
    }
    return open_events | replaced_events | reverted_events


def _revised(
    *, resolution: Resolution, changes: _SureChanges, reverted_events: set[ElementId]
) -> Resolution:
    """A settled resolution with the sure changes of the second round."""
    kept = [edit for edit in resolution.edits if not changes.replaces(edit)]
    # With the made change gone, another one of the same note must not take its place:
    # it was never made, so it is left to the user.
    if any(event_id_of_element(edit.element_id) in reverted_events for edit in kept):
        return replace(resolution, is_left_to_user=True)
    if len(kept) == len(resolution.edits):
        return resolution
    edits = tuple(
        changes.edits[edit.element_id] if changes.replaces(edit) else edit
        for edit in resolution.edits
        if not _is_taken_back(edit=edit, changes=changes)
    )
    # Changes the second round did not look at stay as sure as they were.
    certainty = resolution.certainty if kept else Certainty.SURE
    return replace(resolution, edits=edits, certainty=certainty)


def _is_taken_back(*, edit: ScoreEdit, changes: _SureChanges) -> bool:
    """Whether the second round brings the note back to how it was read."""
    return changes.replaces(edit) and edit.element_id in changes.back_to_read


def _events_of(resolution: Resolution) -> set[ElementId]:
    element_ids = (resolution.element_id, *(edit.element_id for edit in resolution.edits))
    return {event_id_of_element(element_id) for element_id in element_ids}


def _is_made(*, edit: ScoreEdit, notes: dict[ElementId, NoteReading]) -> bool:
    note = notes.get(edit.element_id)
    if isinstance(edit, RemoveTie):
        return note is not None and not note.tied_to_next
    return isinstance(edit, ReplaceEvent) and edit.replacement == note


def _is_as_read(*, edit: ScoreEdit, notes: dict[ElementId, NoteReading]) -> bool:
    return isinstance(edit, ReplaceEvent) and edit.replacement == notes.get(edit.element_id)


def _notes(score: Score) -> dict[ElementId, NoteReading]:
    elements = chain.from_iterable(
        notes_and_rests_of_measure(measure) for measure in _measures(score)
    )
    return {
        element.element_id: NoteReading(
            pitch=element.pitch, duration=element.duration, tied_to_next=element.tied_to_next
        )
        for element in elements
        if isinstance(element, Note)
    }


def _measures(score: Score) -> Iterator[Measure]:
    return chain.from_iterable(part.measures for part in score.parts)


def _measure_indexes(*, score: Score, event_ids: frozenset[ElementId]) -> frozenset[int]:
    """The bars that hold one of the events."""
    return frozenset(
        measure.index
        for measure in _measures(score)
        if any(
            event_id_of_element(element.element_id) in event_ids
            for element in notes_and_rests_of_measure(measure)
        )
    )


def _new_resolution(*, answer: Verdict, sheet_source_number: int | None) -> Resolution:
    """Settle a note the first round did not change by a sure answer of the second."""
    return Resolution(
        element_id=answer.doubt.element_id,
        issue_id=None,
        edits=answer.edits,
        certainty=Certainty.SURE,
        sheet_source_number=sheet_source_number,
    )


def _reverted_events(*, first: tuple[Resolution, ...], changes: _SureChanges) -> set[ElementId]:
    """Return the notes whose change from the first round the second one takes back."""
    return {
        event_id_of_element(edit.element_id)
        for resolution in first
        if not resolution.is_left_to_user
        for edit in resolution.edits
        if edit.element_id in changes.back_to_read and changes.was_made(edit)
    }
