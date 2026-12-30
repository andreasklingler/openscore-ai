"""Correct the bars that cannot be right before the user reviews the score.

A bar whose notes and rests do not add up to its time signature is never valid, so the most
likely duration fix is applied and the voice keeps what was read. The measure duration check
then reports the bar with the other choices. On a page retry, bars the user already decided on
keep what they held.
"""

from dataclasses import dataclass, replace
from itertools import chain
from typing import assert_never

from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.handling.replay import DecisionReplay, replay_accepted_decisions
from app.domain.review.model.edits.bar_edit_types import (
    RestoreReadEvents,
    SetPrintedClef,
    SetPrintedKeySignature,
    SetVoice,
)
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    AppendRest,
    InsertEvent,
    KeepAsRead,
    RemoveChordNote,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import (
    SetArticulations,
    SetDynamic,
    SetKeySignature,
    SetLyrics,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.review.model.issues.duration_issue_target import (
    DurationIssueTarget,
    duration_issue_target,
)
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    voices_corrected_by_user,
)
from app.domain.review.rule_checks.basics.check_context import build_check_context
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.review.rule_checks.rhythm.measure_duration import (
    VoiceCorrection,
    corrections_to_pre_apply,
)
from app.domain.score.basics.element_id import ElementId, is_event_of_voice, voice_id_of_bar
from app.domain.score.basics.provenance import AlternativeReading, NoteReading, Provenance
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score, part_with_measures


@dataclass(frozen=True, slots=True, kw_only=True)
class PreCorrection:
    """A score with its bars corrected.

    Attributes:
        score: The corrected score.
        corrected_voice_count: How many voices of bars were changed.
    """

    score: Score
    corrected_voice_count: int


def pre_correct_bars(score: Score) -> PreCorrection:
    """Apply the best duration fix to every voice that cannot be right as read.

    Args:
        score: The score as assembled from the pages. It is not modified.
    """
    context = build_check_context(
        score=score, settings=RuleCheckSettings(), failed_page_numbers=frozenset()
    )
    corrections = corrections_to_pre_apply(context)
    corrected_score = score
    for correction in corrections:
        corrected_score = _score_with_correction(score=corrected_score, correction=correction)
    return PreCorrection(score=corrected_score, corrected_voice_count=len(corrections))


def _score_with_correction(*, score: Score, correction: VoiceCorrection) -> Score:
    """Apply the fix, remember what was read and keep how sure the AI was.

    The user confirmed nothing here, so changed notes keep their confidence and alternatives.
    """
    voice_as_read = _voice_of(score=score, correction=correction)
    fixed_score = apply_suggested_fix(score=score, fix=correction.fix)
    fixed_voice = _voice_of(score=fixed_score, correction=correction)
    elements_as_read = chain.from_iterable(map(notes_and_rests_of_event, voice_as_read.events))
    read_elements = {element.element_id: element for element in elements_as_read}
    measure = _find_measure(score=score, measure_id=correction.measure_id)
    if measure is None:
        message = f"the score has no measure {correction.measure_id}"
        raise ValueError(message)
    corrected_voice = replace(
        fixed_voice,
        events=tuple(
            _unconfirmed_event(
                event=event, read_elements=read_elements, added_provenance=measure.provenance
            )
            for event in fixed_voice.events
        ),
        events_as_read=voice_as_read.events,
    )
    return _score_with_voice(
        score=fixed_score, measure_id=correction.measure_id, voice=corrected_voice
    )


def _unconfirmed_event(
    *, event: Event, read_elements: dict[ElementId, Note | Rest], added_provenance: Provenance
) -> Event:
    """Give every note and rest the provenance of something the user has not confirmed."""
    match event:
        case Note():
            return _unconfirmed_note(note=event, read=read_elements.get(event.element_id))
        case Rest():
            read = read_elements.get(event.element_id)
            provenance = added_provenance if read is None else read.provenance
            return replace(event, provenance=provenance)
        case Chord():
            notes = tuple(
                _unconfirmed_note(note=note, read=read_elements.get(note.element_id))
                for note in event.notes
            )
            return Chord(notes=notes)


def _unconfirmed_note(*, note: Note, read: Note | Rest | None) -> Note:
    """The read provenance; other readings of a changed note keep its corrected duration."""
    if read is None:
        return note
    if read.duration == note.duration:
        return replace(note, provenance=read.provenance)
    current_reading = NoteReading(
        pitch=note.pitch, duration=note.duration, tied_to_next=note.tied_to_next
    )
    alternatives: list[AlternativeReading] = []
    for alternative in read.provenance.alternative_readings:
        reading = replace(alternative.reading, duration=note.duration)
        is_another_choice = reading != current_reading
        if is_another_choice:
            alternatives.append(replace(alternative, reading=reading))
    provenance = replace(read.provenance, alternative_readings=tuple(alternatives))
    return replace(note, provenance=provenance)


def unconfirmed_corrected_element_ids(
    *, score: Score, decisions: tuple[RecordedDecision, ...]
) -> frozenset[ElementId]:
    """A note stays unconfirmed until the user decided on its corrected voice or edited it.

    Exports mark these, so a bar nobody confirmed can be told from one read this way.

    Args:
        score: A score version with its pre-corrections.
        decisions: The job's decisions.
    """
    decided_voices = frozenset(_split_decisions(decisions).duration_targets)
    user_voice_ids = voices_corrected_by_user(decisions)
    measures = chain.from_iterable(part.measures for part in score.parts)
    element_ids: set[ElementId] = set()
    for measure in measures:
        for voice in _corrected_voices(measure):
            target = DurationIssueTarget(
                measure_id=measure.element_id, voice_number=voice.voice_number
            )
            voice_id = voice_id_of_bar(
                measure_id=measure.element_id, voice_number=voice.voice_number
            )
            if target not in decided_voices and voice_id not in user_voice_ids:
                element_ids.update(_element_ids_of(voice))
    return frozenset(element_ids)


def _corrected_voices(measure: Measure) -> list[Voice]:
    """The voices the app corrected keep what was read."""
    return [voice for voice in measure.voices if voice.events_as_read is not None]


def _element_ids_of(voice: Voice) -> list[ElementId]:
    elements = chain.from_iterable(map(notes_and_rests_of_event, voice.events))
    return [element.element_id for element in elements]


def _edit_changes_voice(*, edit: ScoreEdit, decided_voice: DurationIssueTarget) -> bool:
    """Whether the edit changes this voice; signs printed in the measure are not in it."""
    match edit:
        case AppendRest() | InsertEvent() | RestoreReadEvents():
            return (edit.element_id, edit.voice_number) == (
                decided_voice.measure_id,
                decided_voice.voice_number,
            )
        case SetVoice():
            return (edit.element_id, edit.voice.voice_number) == (
                decided_voice.measure_id,
                decided_voice.voice_number,
            )
        case (
            ReplaceEvent()
            | SetLyrics()
            | SetArticulations()
            | RemoveTie()
            | RemoveEvent()
            | RemoveChordNote()
            | AddChordNote()
        ):
            return is_event_of_voice(
                element_id=edit.element_id,
                measure_id=decided_voice.measure_id,
                voice_number=decided_voice.voice_number,
            )
        case (
            SetPrintedKeySignature()
            | SetPrintedClef()
            | SetDynamic()
            | SetWords()
            | SetRepeatSigns()
            | SetSpanner()
            | SetTimeSignature()
            | SetKeySignature()
            | KeepAsRead()
        ):
            return False
        case _:
            assert_never(edit)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SplitDecisions:
    """The decided duration voices apart from all other decisions, each in the order made."""

    duration_targets: tuple[DurationIssueTarget, ...]
    other_decisions: tuple[RecordedDecision, ...]


def _split_decisions(decisions: tuple[RecordedDecision, ...]) -> _SplitDecisions:
    duration_targets: list[DurationIssueTarget] = []
    other_decisions: list[RecordedDecision] = []
    for decision in decisions:
        target = duration_issue_target(decision.issue_id)
        if target is None:
            other_decisions.append(decision)
        else:
            duration_targets.append(target)
    return _SplitDecisions(
        duration_targets=tuple(duration_targets), other_decisions=tuple(other_decisions)
    )


def replay_keeping_decided_bars(
    *, score: Score, previous_score: Score, decisions: tuple[RecordedDecision, ...]
) -> DecisionReplay:
    """Replay the accepted fixes on a score assembled again, keeping decided bars as they were.

    A voice with a decided duration issue is taken over from the previous version, which holds
    every fix accepted on it. So it is taken over last, and a fix that no longer applies to
    such a bar is not stale: its result is already there.

    Args:
        score: The score assembled and pre-corrected again. It is not modified.
        previous_score: The version the user last saw.
        decisions: The job's decisions in the order they were made.
    """
    split = _split_decisions(decisions)
    replay = replay_accepted_decisions(score=score, decisions=split.other_decisions)
    decided_bars = _decided_bars(previous_score=previous_score, targets=split.duration_targets)
    kept_score = replay.score
    for bar in decided_bars:
        kept_score = _score_keeping_voice(score=kept_score, bar=bar)
    decided_voices = [bar.target for bar in decided_bars]
    stale_decisions = tuple(
        decision
        for decision in replay.stale_decisions
        if not _edits_one_of(decision=decision, decided_voices=decided_voices)
    )
    return DecisionReplay(score=kept_score, stale_decisions=stale_decisions)


@dataclass(frozen=True, slots=True, kw_only=True)
class _DecidedBar:
    """A decided voice and its bar in the version the user last saw."""

    target: DurationIssueTarget
    previous_measure: Measure


def _decided_bars(
    *, previous_score: Score, targets: tuple[DurationIssueTarget, ...]
) -> list[_DecidedBar]:
    """The decided voices whose bar the previous version has."""
    decided_bars: list[_DecidedBar] = []
    for target in targets:
        previous_measure = _find_measure(score=previous_score, measure_id=target.measure_id)
        if previous_measure is not None:
            decided_bars.append(_DecidedBar(target=target, previous_measure=previous_measure))
    return decided_bars


def _score_keeping_voice(*, score: Score, bar: _DecidedBar) -> Score:
    """The score with the decided voice as the user last saw it, if the bar held it."""
    for voice in bar.previous_measure.voices:
        if voice.voice_number == bar.target.voice_number:
            return _score_with_voice(score=score, measure_id=bar.target.measure_id, voice=voice)
    return score


def _edits_one_of(*, decision: RecordedDecision, decided_voices: list[DurationIssueTarget]) -> bool:
    """Whether the decision changes the notes and rests of one of the voices."""
    return any(
        _changes_one_of(edit=edit, decided_voices=decided_voices)
        for edit in decision.accepted_edits
    )


def _changes_one_of(*, edit: ScoreEdit, decided_voices: list[DurationIssueTarget]) -> bool:
    return any(
        _edit_changes_voice(edit=edit, decided_voice=decided_voice)
        for decided_voice in decided_voices
    )


def _find_measure(*, score: Score, measure_id: ElementId) -> Measure | None:
    for part in score.parts:
        for measure in part.measures:
            if measure.element_id == measure_id:
                return measure
    return None


def _voice_of(*, score: Score, correction: VoiceCorrection) -> Voice:
    measure = _find_measure(score=score, measure_id=correction.measure_id)
    if measure is not None:
        for voice in measure.voices:
            if voice.voice_number == correction.voice_number:
                return voice
    message = f"the score has no voice {correction.voice_number} in {correction.measure_id}"
    raise ValueError(message)


def _score_with_voice(*, score: Score, measure_id: ElementId, voice: Voice) -> Score:
    """A new score with the voice of the same number in that measure replaced."""
    new_parts = tuple(
        _part_with_voice(part=part, measure_id=measure_id, voice=voice) for part in score.parts
    )
    return replace(score, parts=new_parts)


def _part_with_voice(*, part: Part, measure_id: ElementId, voice: Voice) -> Part:
    new_measures = tuple(
        _measure_with_voice(measure=measure, voice=voice)
        if measure.element_id == measure_id
        else measure
        for measure in part.measures
    )
    return part_with_measures(part=part, measures=new_measures)


def _measure_with_voice(*, measure: Measure, voice: Voice) -> Measure:
    new_voices = tuple(
        voice if old_voice.voice_number == voice.voice_number else old_voice
        for old_voice in measure.voices
    )
    return replace(measure, voices=new_voices)
