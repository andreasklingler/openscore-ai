"""Check: the notes and rests of each voice must fill the measure exactly.

A voice fits its measure when it has events, does not mix a full-measure rest with other events,
and its event lengths add up to the length the time signature in force asks for.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import chain
from typing import assert_never

from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.model.edits.bar_edit_types import RestoreReadEvents
from app.domain.review.model.issues.duration_issue_target import MEASURE_DURATION_CHECK_NAME
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import (
    describe_beat_count,
    describe_time_signature,
)
from app.domain.review.rule_checks.rhythm.duration_fixes import (
    fixes_from_alternative_readings,
    ranked_fixes,
)
from app.domain.review.rule_checks.rhythm.fix_candidates import VoiceToFix
from app.domain.review.rule_checks.rhythm.fix_exemptions import (
    ScoreLengths,
    VoiceLength,
    voices_with_time_signature,
)
from app.domain.review.rule_checks.rhythm.voice_fit import (
    EventFit,
    Mismatch,
    fit_of_timed_event,
    mismatch_of_event_fits,
    total_length,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.events import Event, Note, notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Score
from app.domain.score.views.timed_events import TimedVoiceInMeasure, timed_voice_events


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceToCheck:
    """One voice in one measure, with what it needs to fill."""

    measure: Measure
    voice_number: int
    voice_in_measure: TimedVoiceInMeasure
    time_signature: TimeSignature


def check_measure_duration(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find voices whose notes and rests do not fill their measure exactly.

    A voice that was corrected before the review and fills its measure is reported too, with
    what was read as one of the choices.

    Measures without a time signature in force are skipped;
    `check_missing_start_signatures` reports the missing one.

    Where the voice may be right as read (a pickup, a split bar, a doubtful time signature)
    or was not read (padding), the only fix offered is the one alternative reading that makes
    it fit, if exactly one does. Elsewhere up to three ranked fixes are offered.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per voice that does not fit, with the voice number as finding key.
    """
    score_lengths = _score_lengths(context.score)
    issues: list[ReviewIssue] = []
    for voice_to_check in _all_voices_with_time_signature(context):
        issue = _issue_of_voice(
            score=context.score, voice_to_check=voice_to_check, score_lengths=score_lengths
        )
        if issue is not None:
            issues.append(issue)
    return tuple(issues)


def _all_voices_with_time_signature(context: CheckContext) -> Iterator[_VoiceToCheck]:
    return chain.from_iterable(map(_voices_with_time_signature, context.part_views))


def _issue_of_voice(
    *, score: Score, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths
) -> ReviewIssue | None:
    """A voice is reported if it does not fill its bar, or was corrected to fill it."""
    mismatch = _mismatch_of_voice(voice_to_check)
    if mismatch is not None:
        fixes = _fixes_for_voice(voice_to_check=voice_to_check, score_lengths=score_lengths)
        return _mismatch_issue(voice_to_check=voice_to_check, mismatch=mismatch, fixes=fixes)
    if _events_as_read(voice_to_check) is not None:
        return _corrected_issue(
            score=score, voice_to_check=voice_to_check, score_lengths=score_lengths
        )
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceCorrection:
    """The fix to apply to one voice before the review.

    Attributes:
        measure_id: The measure.
        voice_number: The voice line.
        fix: The most likely way to make the voice fill its measure.
    """

    measure_id: ElementId
    voice_number: int
    fix: SuggestedFix


def corrections_to_pre_apply(context: CheckContext) -> tuple[VoiceCorrection, ...]:
    """The best fix of every voice that does not fill its measure and cannot be right as read."""
    score_lengths = _score_lengths(context.score)
    corrections: list[VoiceCorrection] = []
    for voice_to_check in _all_voices_with_time_signature(context):
        correction = _correction_of_voice(
            voice_to_check=voice_to_check, score_lengths=score_lengths
        )
        if correction is not None:
            corrections.append(correction)
    return tuple(corrections)


def _correction_of_voice(
    *, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths
) -> VoiceCorrection | None:
    """The app corrects a voice that is surely wrong, if there is a fix for it."""
    fills_measure = _mismatch_of_voice(voice_to_check) is None
    if fills_measure:
        return None
    if _may_be_right_as_read(voice_to_check=voice_to_check, score_lengths=score_lengths):
        return None
    fixes = ranked_fixes(_voice_to_fix(voice_to_check=voice_to_check, score_lengths=score_lengths))
    if fixes:
        return VoiceCorrection(
            measure_id=voice_to_check.measure.element_id,
            voice_number=voice_to_check.voice_number,
            fix=fixes[0],
        )
    return None


def _events_as_read(voice_to_check: _VoiceToCheck) -> tuple[Event, ...] | None:
    for voice in voice_to_check.measure.voices:
        if voice.voice_number == voice_to_check.voice_number:
            return voice.events_as_read
    return None


def _voices_with_time_signature(part_views: PartViews) -> list[_VoiceToCheck]:
    voices_to_check: list[_VoiceToCheck] = []
    for voice_number, voice_in_measure in _measure_voices(part_views):
        measure_index = voice_in_measure.measure_index
        time_signature = part_views.signatures_per_measure[measure_index].time_signature
        if time_signature is not None:
            voice_to_check = _VoiceToCheck(
                measure=part_views.part.measures[measure_index],
                voice_number=voice_number,
                voice_in_measure=voice_in_measure,
                time_signature=time_signature,
            )
            voices_to_check.append(voice_to_check)
    return voices_to_check


def _measure_voices(part_views: PartViews) -> Iterator[tuple[int, TimedVoiceInMeasure]]:
    """Every voice of every bar, with the number of its voice line."""
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            yield voice_line.voice_number, voice_in_measure


def _event_fits(voice_in_measure: TimedVoiceInMeasure) -> list[EventFit]:
    return [fit_of_timed_event(timed_event) for timed_event in voice_in_measure.events]


def _mismatch_of_voice(voice_to_check: _VoiceToCheck) -> Mismatch | None:
    return mismatch_of_event_fits(
        event_fits=_event_fits(voice_to_check.voice_in_measure),
        measure_length=voice_to_check.time_signature.measure_length(),
    )


def _voice_length(
    *, voice_in_measure: TimedVoiceInMeasure, time_signature: TimeSignature
) -> VoiceLength:
    event_fits = _event_fits(voice_in_measure)
    mismatch = mismatch_of_event_fits(
        event_fits=event_fits, measure_length=time_signature.measure_length()
    )
    return VoiceLength(
        measure_index=voice_in_measure.measure_index,
        time_signature=time_signature,
        total=total_length(event_fits),
        rhythm=tuple(event_fit.length for event_fit in event_fits),
        fills_measure=mismatch is None,
    )


def _score_lengths(score: Score) -> ScoreLengths:
    voices = tuple(
        _voice_length(voice_in_measure=voice.voice_in_measure, time_signature=voice.time_signature)
        for voice in voices_with_time_signature(score)
    )
    last_measure_index = max(len(part.measures) for part in score.parts) - 1
    return ScoreLengths(voices=voices, last_measure_index=last_measure_index)


def _voice_to_fix(*, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths) -> VoiceToFix:
    measure = voice_to_check.measure
    return VoiceToFix(
        measure_id=measure.element_id,
        voice_number=voice_to_check.voice_number,
        events=voice_to_check.voice_in_measure.events,
        measure_length=voice_to_check.time_signature.measure_length(),
        reference_rhythms=score_lengths.reference_rhythms(measure.index),
    )


def _may_be_right_as_read(*, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths) -> bool:
    """A padded measure, or a voice that is likely short or long on purpose."""
    if voice_to_check.measure.provenance.origin is not ProvenanceOrigin.READ:
        return True
    voice_length = _voice_length(
        voice_in_measure=voice_to_check.voice_in_measure,
        time_signature=voice_to_check.time_signature,
    )
    return score_lengths.may_be_right_as_read(voice_length)


def _fixes_for_voice(
    *, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths
) -> tuple[SuggestedFix, ...]:
    """A voice that may be right is offered only the one alternative reading that fills it."""
    voice_to_fix = _voice_to_fix(voice_to_check=voice_to_check, score_lengths=score_lengths)
    if _may_be_right_as_read(voice_to_check=voice_to_check, score_lengths=score_lengths):
        alternative_fixes = fixes_from_alternative_readings(voice_to_fix)
        return alternative_fixes if len(alternative_fixes) == 1 else ()
    return ranked_fixes(voice_to_fix)


def _corrected_issue(
    *, score: Score, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths
) -> ReviewIssue:
    """Say what was changed, and offer the other ways and what was read."""
    measure = voice_to_check.measure
    voice_number = voice_to_check.voice_number
    events_as_read = _events_as_read(voice_to_check)
    if events_as_read is None:
        message = f"voice {voice_number} of {measure.element_id} was not corrected"
        raise ValueError(message)
    read_events = timed_voice_events(
        voice=Voice(voice_number=voice_number, events=events_as_read),
        measure_index=measure.index,
        time_signature=voice_to_check.time_signature,
    )
    restore = RestoreReadEvents(element_id=measure.element_id, voice_number=voice_number)
    voice_to_fix = replace(
        _voice_to_fix(voice_to_check=voice_to_check, score_lengths=score_lengths),
        events=read_events,
    )
    applied_descriptions: list[str] = []
    other_fixes: list[SuggestedFix] = []
    for fix in ranked_fixes(voice_to_fix):
        other_fix = SuggestedFix(description=fix.description, edits=(restore, *fix.edits))
        if _gives_current_events(score=score, fix=other_fix, voice_to_check=voice_to_check):
            applied_descriptions.append(fix.description)
        else:
            other_fixes.append(other_fix)
    other_fixes.append(SuggestedFix(description="Restore what was read", edits=(restore,)))
    applied_text = f": {applied_descriptions[0]}" if applied_descriptions else ""
    time_signature = voice_to_check.time_signature
    read_length = total_length([fit_of_timed_event(timed_event) for timed_event in read_events])
    message = (
        f"Corrected automatically{applied_text}. Voice {voice_number} was read with "
        f"{describe_beat_count(read_length * time_signature.beat_unit)} beats, but the "
        f"{describe_time_signature(time_signature)} time signature needs "
        f"{time_signature.beats}."
    )
    content = _IssueContent(message=message, fixes=tuple(other_fixes), is_pre_corrected=True)
    return _measure_issue(voice_to_check=voice_to_check, content=content)


def _gives_current_events(
    *, score: Score, fix: SuggestedFix, voice_to_check: _VoiceToCheck
) -> bool:
    """Whether applying the fix ends with what the voice holds now."""
    fixed_score = apply_suggested_fix(score=score, fix=fix)
    current_events = [timed.event for timed in voice_to_check.voice_in_measure.events]
    fixed_events = _events_of_voice(score=fixed_score, voice_to_check=voice_to_check)
    return _written_content(fixed_events) == _written_content(current_events)


def _events_of_voice(*, score: Score, voice_to_check: _VoiceToCheck) -> tuple[Event, ...]:
    measures = chain.from_iterable(part.measures for part in score.parts)
    measure_id = voice_to_check.measure.element_id
    measure = next(measure for measure in measures if measure.element_id == measure_id)
    voice_number = voice_to_check.voice_number
    return next(voice.events for voice in measure.voices if voice.voice_number == voice_number)


def _written_content(events: Sequence[Event]) -> list[list[tuple[object, ...]]]:
    """What is written, without ids and provenance."""
    return [
        [
            (element.duration, element.pitch, element.tied_to_next)
            if isinstance(element, Note)
            else (element.duration,)
            for element in notes_and_rests_of_event(event)
        ]
        for event in events
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class _IssueContent:
    """What a measure duration issue says and offers."""

    message: str
    fixes: tuple[SuggestedFix, ...]
    is_pre_corrected: bool = False


def _mismatch_issue(
    *, voice_to_check: _VoiceToCheck, mismatch: Mismatch, fixes: tuple[SuggestedFix, ...]
) -> ReviewIssue:
    message = _mismatch_message(voice_to_check=voice_to_check, mismatch=mismatch)
    content = _IssueContent(message=message, fixes=fixes)
    return _measure_issue(voice_to_check=voice_to_check, content=content)


def _measure_issue(*, voice_to_check: _VoiceToCheck, content: _IssueContent) -> ReviewIssue:
    measure = voice_to_check.measure
    issue_id = issue_id_for_element(
        check_name=MEASURE_DURATION_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=str(voice_to_check.voice_number),
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    best_fix = content.fixes[0] if content.fixes else None
    return ReviewIssue(
        issue_id=issue_id,
        check_name=MEASURE_DURATION_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=content.message,
        suggested_action=best_fix,
        other_fixes=content.fixes[1:],
        is_pre_corrected=content.is_pre_corrected,
    )


def _mismatch_message(*, voice_to_check: _VoiceToCheck, mismatch: Mismatch) -> str:
    voice_number = voice_to_check.voice_number
    time_signature = voice_to_check.time_signature
    time_signature_text = describe_time_signature(time_signature)
    match mismatch:
        case Mismatch.EMPTY_VOICE:
            return (
                f"Voice {voice_number} of this measure is empty, but the {time_signature_text} "
                f"time signature needs {time_signature.beats} beats."
            )
        case Mismatch.FULL_MEASURE_REST_WITH_OTHERS:
            return f"Voice {voice_number} mixes a full-measure rest with other notes or rests."
        case Mismatch.WRONG_TOTAL_LENGTH:
            event_fits = _event_fits(voice_to_check.voice_in_measure)
            beat_count = total_length(event_fits) * time_signature.beat_unit
            return (
                f"The notes and rests of voice {voice_number} add up to "
                f"{describe_beat_count(beat_count)} beats, but the {time_signature_text} time "
                f"signature needs {time_signature.beats}."
            )
        case _:
            assert_never(mismatch)
