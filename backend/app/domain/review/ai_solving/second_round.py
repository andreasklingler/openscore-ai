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
from app.domain.review.model.edits.note_edit_types import RemoveTie, ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.records.corrected_score import AutomaticCorrections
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
    """In a changed bar, ask about a finding a change caused, or one about a changed note."""
    changed_notes = corrections.changed_event_ids
    findings_after = find_harmony_findings(corrections.score)
    new_findings = set(findings_after) - set(find_harmony_findings(score))
    changed_bars = _measure_indexes(score=score, event_ids=changed_notes)
    questions: list[HarmonyFinding] = []
    for finding in _findings_in_bars(findings=findings_after, bars=changed_bars):
        is_new = finding in new_findings
        is_about_changed_note = event_id_of_element(finding.element_id) in changed_notes
        if is_new or is_about_changed_note:
            questions.append(finding)
    return tuple(questions)


def _findings_in_bars(
    *, findings: tuple[HarmonyFinding, ...], bars: frozenset[int]
) -> list[HarmonyFinding]:
    return [finding for finding in findings if finding.measure_index in bars]


def resolutions_after_second_round(results: RoundResults) -> tuple[Resolution, ...]:
    """A sure answer of the second round overrules what the first round did to a note.

    A change the first round made of a note is replaced; one that brings the note back to how
    it was read is dropped. A note the first round did not change gets a resolution of its own,
    unless a suggestion about it is still left to the user.
    """
    sure_answers = _sure_answers(results.second)
    changes = _sure_changes(sure_answers=sure_answers, results=results)
    taken_back_notes = _reverted_events(first=results.first, changes=changes)
    revised = [
        _after_second_round(
            resolution=resolution, changes=changes, reverted_events=taken_back_notes
        )
        for resolution in results.first
    ]
    answered_notes = _notes_already_answered(
        first=results.first, changes=changes, reverted_events=taken_back_notes
    )
    for answer in sure_answers:
        is_unanswered = event_id_of_element(answer.doubt.element_id) not in answered_notes
        if is_unanswered:
            revised.append(
                _new_resolution(answer=answer, sheet_source_number=results.sheet_source_number)
            )
    return tuple(revised)


def _sure_answers(answers: tuple[Verdict, ...]) -> list[Verdict]:
    """The second round counts only where it is sure and changes something."""
    sure_answers: list[Verdict] = []
    for answer in answers:
        is_sure = answer.certainty is Certainty.SURE
        has_edits = bool(answer.edits)
        if is_sure and has_edits:
            sure_answers.append(answer)
    return sure_answers


def _sure_changes(*, sure_answers: list[Verdict], results: RoundResults) -> "_SureChanges":
    # By note, not by event: the notes of a chord are answered one by one.
    edits: dict[ElementId, ScoreEdit] = {}
    for answer in sure_answers:
        for edit in answer.edits:
            edits[edit.element_id] = edit
    notes_as_read = note_readings_by_id(results.score_as_read)
    back_to_read = frozenset(
        element_id
        for element_id, edit in edits.items()
        if _is_as_read(edit=edit, notes=notes_as_read)
    )
    return _SureChanges(
        edits=edits,
        notes_after_first=note_readings_by_id(results.score_after_first),
        back_to_read=back_to_read,
    )


def _after_second_round(
    *, resolution: Resolution, changes: "_SureChanges", reverted_events: set[ElementId]
) -> Resolution:
    """What is still open for the user stays as it is."""
    if resolution.is_left_to_user:
        return resolution
    return _revised(resolution=resolution, changes=changes, reverted_events=reverted_events)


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

    def keeps(self, edit: ScoreEdit) -> bool:
        return not self.replaces(edit)

    def brings_new_reading(self, edit: ScoreEdit) -> bool:
        """Whether it replaces the edit by something other than what was read."""
        return self.replaces(edit) and edit.element_id not in self.back_to_read


def _notes_already_answered(
    *, first: tuple[Resolution, ...], changes: _SureChanges, reverted_events: set[ElementId]
) -> set[ElementId]:
    """The second round gives no new answer for a note the first round dealt with."""
    answered = set(reverted_events)
    for resolution in first:
        if resolution.is_left_to_user:
            answered |= _events_of(resolution)
        else:
            answered |= _notes_replaced(resolution=resolution, changes=changes)
    return answered


def _notes_replaced(*, resolution: Resolution, changes: _SureChanges) -> set[ElementId]:
    return {
        event_id_of_element(edit.element_id) for edit in resolution.edits if changes.replaces(edit)
    }


def _revised(
    *, resolution: Resolution, changes: _SureChanges, reverted_events: set[ElementId]
) -> Resolution:
    """A change the app made follows the second round's answer about the same note."""
    kept = [edit for edit in resolution.edits if changes.keeps(edit)]
    # With the made change gone, another one of the same note must not take its place:
    # it was never made, so it is left to the user.
    is_left_without_its_change = any(
        event_id_of_element(edit.element_id) in reverted_events for edit in kept
    )
    if is_left_without_its_change:
        return replace(resolution, is_left_to_user=True)
    is_untouched = len(kept) == len(resolution.edits)
    if is_untouched:
        return resolution
    # Changes the second round did not look at stay as sure as they were.
    certainty = resolution.certainty if kept else Certainty.SURE
    edits = _edits_after_second_round(edits=resolution.edits, changes=changes)
    return replace(resolution, edits=edits, certainty=certainty)


def _edits_after_second_round(
    *, edits: tuple[ScoreEdit, ...], changes: _SureChanges
) -> tuple[ScoreEdit, ...]:
    """Keep the edits it says nothing about, and take its new reading for the others."""
    revised: list[ScoreEdit] = []
    for edit in edits:
        if changes.keeps(edit):
            revised.append(edit)
        elif changes.brings_new_reading(edit):
            revised.append(changes.edits[edit.element_id])
    return tuple(revised)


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


def note_readings_by_id(score: Score) -> dict[ElementId, NoteReading]:
    """Every note of the score as its pitch and length, by id."""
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
    """A note is taken back if the second round brings a made change back to what was read."""
    reverted: set[ElementId] = set()
    for resolution in _changes_made(first):
        for edit in resolution.edits:
            is_back_to_read = edit.element_id in changes.back_to_read
            if is_back_to_read and changes.was_made(edit):
                reverted.add(event_id_of_element(edit.element_id))
    return reverted


def _changes_made(first: tuple[Resolution, ...]) -> list[Resolution]:
    """The resolutions of the first round that the app did not leave to the user."""
    return [resolution for resolution in first if not resolution.is_left_to_user]
