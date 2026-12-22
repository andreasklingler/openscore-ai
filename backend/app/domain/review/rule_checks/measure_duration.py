"""Check: the notes and rests of each voice must fill the measure exactly.

A voice fits its measure when it has events, does not mix a full-measure rest with other events,
and its event lengths add up to the length the time signature in force asks for.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import assert_never

from app.domain.review.edits import ReplaceEvent
from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.descriptions import (
    describe_beat_count,
    describe_reading,
    describe_time_signature,
)
from app.domain.score.duration import Duration
from app.domain.score.events import (
    Chord,
    Note,
    Rest,
    alternatives_that_can_replace,
    notes_and_rests_of_event,
)
from app.domain.score.measure import Measure
from app.domain.score.provenance import EventReading, NoteReading, RestReading
from app.domain.score.score_position import MEASURE_START, ScorePosition
from app.domain.score.signatures import TimeSignature
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceInMeasure

MEASURE_DURATION_CHECK_NAME = "measure_duration"


class _Mismatch(StrEnum):
    """Why a voice does not fill its measure."""

    EMPTY_VOICE = "empty_voice"
    FULL_MEASURE_REST_WITH_OTHERS = "full_measure_rest_with_others"
    WRONG_TOTAL_LENGTH = "wrong_total_length"


@dataclass(frozen=True, slots=True, kw_only=True)
class _EventFit:
    """What an event, or a reading in its place, adds to the measure."""

    length: Fraction
    is_full_measure_rest: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceToCheck:
    """One voice in one measure, with what it needs to fill."""

    measure: Measure
    voice_number: int
    voice_in_measure: TimedVoiceInMeasure
    time_signature: TimeSignature


def check_measure_duration(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find voices whose notes and rests do not fill their measure exactly.

    Measures without a time signature in force are skipped;
    `check_missing_start_signatures` reports the missing one. The fix is the one alternative
    reading that makes the voice fit, if exactly one does.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per voice that does not fit, with the voice number as finding key.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        for voice_to_check in _voices_with_time_signature(part_views):
            mismatch = _mismatch_of_voice(voice_to_check)
            if mismatch is not None:
                issue = _mismatch_issue(voice_to_check=voice_to_check, mismatch=mismatch)
                issues.append(issue)
    return tuple(issues)


def _voices_with_time_signature(part_views: PartViews) -> list[_VoiceToCheck]:
    voices_to_check: list[_VoiceToCheck] = []
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            measure_index = voice_in_measure.measure_index
            signatures = part_views.signatures_per_measure[measure_index]
            if signatures.time_signature is None:
                continue
            voice_to_check = _VoiceToCheck(
                measure=part_views.part.measures[measure_index],
                voice_number=voice_line.voice_number,
                voice_in_measure=voice_in_measure,
                time_signature=signatures.time_signature,
            )
            voices_to_check.append(voice_to_check)
    return voices_to_check


def _mismatch_of_voice(voice_to_check: _VoiceToCheck) -> _Mismatch | None:
    event_fits = [
        _fit_of_timed_event(timed_event) for timed_event in voice_to_check.voice_in_measure.events
    ]
    return _mismatch_of_event_fits(
        event_fits=event_fits, measure_length=voice_to_check.time_signature.measure_length()
    )


def _mismatch_of_event_fits(
    *, event_fits: Sequence[_EventFit], measure_length: Fraction
) -> _Mismatch | None:
    """Return why the events do not fill the measure, or `None` when they fill it exactly."""
    if len(event_fits) == 0:
        return _Mismatch.EMPTY_VOICE
    has_full_measure_rest = any(event_fit.is_full_measure_rest for event_fit in event_fits)
    if has_full_measure_rest and len(event_fits) > 1:
        return _Mismatch.FULL_MEASURE_REST_WITH_OTHERS
    total_length = _total_length(event_fits)
    if total_length != measure_length:
        return _Mismatch.WRONG_TOTAL_LENGTH
    return None


def _total_length(event_fits: Sequence[_EventFit]) -> Fraction:
    return sum((event_fit.length for event_fit in event_fits), start=Fraction(0))


def _fit_of_timed_event(timed_event: TimedEvent) -> _EventFit:
    """The timed length already counts a full-measure rest as the whole measure."""
    event = timed_event.event
    match event:
        case Note() | Chord():
            return _EventFit(length=timed_event.length, is_full_measure_rest=False)
        case Rest():
            return _EventFit(length=timed_event.length, is_full_measure_rest=event.is_full_measure)
        case _:
            assert_never(event)


def _fit_of_reading(*, reading: EventReading, measure_length: Fraction) -> _EventFit:
    match reading:
        case NoteReading():
            return _EventFit(length=reading.duration.length(), is_full_measure_rest=False)
        case RestReading():
            if reading.is_full_measure:
                return _EventFit(length=measure_length, is_full_measure_rest=True)
            return _EventFit(length=reading.duration.length(), is_full_measure_rest=False)
        case _:
            assert_never(reading)


def _replacements_that_fit(voice_to_check: _VoiceToCheck) -> list[ReplaceEvent]:
    """Try every alternative reading of every note and rest in place of its event."""
    measure_length = voice_to_check.time_signature.measure_length()
    events = voice_to_check.voice_in_measure.events
    current_fits = [_fit_of_timed_event(timed_event) for timed_event in events]
    replacements: list[ReplaceEvent] = []
    for event_position, timed_event in enumerate(events):
        for element in notes_and_rests_of_event(timed_event.event):
            alternatives = alternatives_that_can_replace(element=element, event=timed_event.event)
            for alternative in alternatives:
                alternative_fit = _fit_of_reading(
                    reading=alternative.reading, measure_length=measure_length
                )
                fits_with_alternative = list(current_fits)
                fits_with_alternative[event_position] = alternative_fit
                mismatch_with_alternative = _mismatch_of_event_fits(
                    event_fits=fits_with_alternative, measure_length=measure_length
                )
                if mismatch_with_alternative is None:
                    replacement = ReplaceEvent(
                        element_id=element.element_id, replacement=alternative.reading
                    )
                    replacements.append(replacement)
    return _without_repeats_within_chords(replacements=replacements, events=events)


def _without_repeats_within_chords(
    *, replacements: list[ReplaceEvent], events: tuple[TimedEvent, ...]
) -> list[ReplaceEvent]:
    """Keep one of the replacements that change only the duration of one chord the same way.

    A fix on any note of a chord gives all its notes the new duration, so when several notes of
    a chord offer the same new duration, their replacements do the same.
    """
    changes_seen: set[tuple[int, Duration]] = set()
    kept_replacements: list[ReplaceEvent] = []
    for replacement in replacements:
        change = _duration_only_chord_change(replacement=replacement, events=events)
        if change is None:
            kept_replacements.append(replacement)
        elif change not in changes_seen:
            changes_seen.add(change)
            kept_replacements.append(replacement)
    return kept_replacements


def _duration_only_chord_change(
    *, replacement: ReplaceEvent, events: tuple[TimedEvent, ...]
) -> tuple[int, Duration] | None:
    """The chord's place and new duration, if the replacement changes nothing but that."""
    reading = replacement.replacement
    if not isinstance(reading, NoteReading):
        return None
    for event_position, timed_event in enumerate(events):
        event = timed_event.event
        if not isinstance(event, Chord):
            continue
        for note in event.notes:
            is_target = note.element_id == replacement.element_id
            keeps_note = (reading.pitch, reading.tied_to_next) == (note.pitch, note.tied_to_next)
            if is_target and keeps_note:
                return event_position, reading.duration
    return None


def _fix_if_exactly_one_reading_fits(voice_to_check: _VoiceToCheck) -> SuggestedFix | None:
    replacements = _replacements_that_fit(voice_to_check)
    if len(replacements) != 1:
        return None
    only_replacement = replacements[0]
    description = f"Change to {describe_reading(only_replacement.replacement)}"
    return SuggestedFix(description=description, edits=(only_replacement,))


def _mismatch_issue(*, voice_to_check: _VoiceToCheck, mismatch: _Mismatch) -> ReviewIssue:
    measure = voice_to_check.measure
    issue_id = issue_id_for_element(
        check_name=MEASURE_DURATION_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=str(voice_to_check.voice_number),
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=MEASURE_DURATION_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=_mismatch_message(voice_to_check=voice_to_check, mismatch=mismatch),
        suggested_action=_fix_if_exactly_one_reading_fits(voice_to_check),
    )


def _mismatch_message(*, voice_to_check: _VoiceToCheck, mismatch: _Mismatch) -> str:
    voice_number = voice_to_check.voice_number
    time_signature = voice_to_check.time_signature
    time_signature_text = describe_time_signature(time_signature)
    match mismatch:
        case _Mismatch.EMPTY_VOICE:
            return (
                f"Voice {voice_number} of this measure is empty, but the {time_signature_text} "
                f"time signature needs {time_signature.beats} beats."
            )
        case _Mismatch.FULL_MEASURE_REST_WITH_OTHERS:
            return f"Voice {voice_number} mixes a full-measure rest with other notes or rests."
        case _Mismatch.WRONG_TOTAL_LENGTH:
            event_fits = [
                _fit_of_timed_event(timed_event)
                for timed_event in voice_to_check.voice_in_measure.events
            ]
            beat_count = _total_length(event_fits) * time_signature.beat_unit
            return (
                f"The notes and rests of voice {voice_number} add up to "
                f"{describe_beat_count(beat_count)} beats, but the {time_signature_text} time "
                f"signature needs {time_signature.beats}."
            )
        case _:
            assert_never(mismatch)
