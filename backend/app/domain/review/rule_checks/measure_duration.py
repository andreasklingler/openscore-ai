"""Check: the notes and rests of each voice must fill the measure exactly.

A voice fits its measure when it has events, does not mix a full-measure rest with other events,
and its event lengths add up to the length the time signature in force asks for.
"""

from dataclasses import dataclass
from typing import assert_never

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.descriptions import (
    describe_beat_count,
    describe_time_signature,
)
from app.domain.review.rule_checks.duration_fixes import (
    VoiceToFix,
    fixes_from_alternative_readings,
    ranked_fixes,
)
from app.domain.review.rule_checks.fix_exemptions import (
    ScoreLengths,
    VoiceLength,
    voices_with_time_signature,
)
from app.domain.review.rule_checks.voice_fit import (
    EventFit,
    Mismatch,
    fit_of_timed_event,
    mismatch_of_event_fits,
    total_length,
)
from app.domain.score.measure import Measure
from app.domain.score.provenance import ProvenanceOrigin
from app.domain.score.score import Score
from app.domain.score.score_position import MEASURE_START, ScorePosition
from app.domain.score.signatures import TimeSignature
from app.domain.score.views.timed_events import TimedVoiceInMeasure

MEASURE_DURATION_CHECK_NAME = "measure_duration"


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
    for part_views in context.part_views:
        for voice_to_check in _voices_with_time_signature(part_views):
            mismatch = _mismatch_of_voice(voice_to_check)
            if mismatch is not None:
                fixes = _fixes_for_voice(voice_to_check=voice_to_check, score_lengths=score_lengths)
                issue = _mismatch_issue(
                    voice_to_check=voice_to_check, mismatch=mismatch, fixes=fixes
                )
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


def _fixes_for_voice(
    *, voice_to_check: _VoiceToCheck, score_lengths: ScoreLengths
) -> tuple[SuggestedFix, ...]:
    measure = voice_to_check.measure
    voice_length = _voice_length(
        voice_in_measure=voice_to_check.voice_in_measure,
        time_signature=voice_to_check.time_signature,
    )
    voice_to_fix = VoiceToFix(
        measure_id=measure.element_id,
        voice_number=voice_to_check.voice_number,
        events=voice_to_check.voice_in_measure.events,
        measure_length=voice_to_check.time_signature.measure_length(),
        reference_rhythms=score_lengths.reference_rhythms(measure.index),
    )
    is_read = measure.provenance.origin is ProvenanceOrigin.READ
    if is_read and not score_lengths.may_be_right_as_read(voice_length):
        return ranked_fixes(voice_to_fix)
    alternative_fixes = fixes_from_alternative_readings(voice_to_fix)
    if len(alternative_fixes) != 1:
        return ()
    return alternative_fixes


def _mismatch_issue(
    *, voice_to_check: _VoiceToCheck, mismatch: Mismatch, fixes: tuple[SuggestedFix, ...]
) -> ReviewIssue:
    measure = voice_to_check.measure
    issue_id = issue_id_for_element(
        check_name=MEASURE_DURATION_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=str(voice_to_check.voice_number),
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    best_fix = fixes[0] if fixes else None
    return ReviewIssue(
        issue_id=issue_id,
        check_name=MEASURE_DURATION_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=_mismatch_message(voice_to_check=voice_to_check, mismatch=mismatch),
        suggested_action=best_fix,
        other_fixes=fixes[1:],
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
