"""Correct the bars that cannot be right before the user reviews the score.

A bar whose notes and rests do not add up to its time signature is never valid, so the most
likely duration fix is applied and the voice keeps what was read. The measure duration check
then reports the bar with the other choices. On a page retry, bars the user already decided on
keep what they held.
"""

from collections.abc import Collection
from dataclasses import dataclass, replace

from app.domain.review.apply_fix import apply_suggested_fix
from app.domain.review.issue_id import ISSUE_ID_SEPARATOR, IssueId
from app.domain.review.rule_checks.check_context import build_check_context
from app.domain.review.rule_checks.measure_duration import (
    MEASURE_DURATION_CHECK_NAME,
    VoiceCorrection,
    corrections_to_pre_apply,
)
from app.domain.review.rule_checks.settings import RuleCheckSettings
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Event, Note, Rest, notes_and_rests_of_event
from app.domain.score.measure import Measure, Voice
from app.domain.score.provenance import Provenance
from app.domain.score.score import Score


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
    provenances = {
        element.element_id: element.provenance
        for event in voice_as_read.events
        for element in notes_and_rests_of_event(event)
    }
    corrected_voice = replace(
        fixed_voice,
        events=tuple(
            _event_with_provenance(event=event, provenances=provenances)
            for event in fixed_voice.events
        ),
        events_as_read=voice_as_read.events,
    )
    return _score_with_voice(
        score=fixed_score, measure_id=correction.measure_id, voice=corrected_voice
    )


def _event_with_provenance(*, event: Event, provenances: dict[ElementId, Provenance]) -> Event:
    """Give every note and rest that was read its own provenance back."""
    match event:
        case Note() | Rest():
            return replace(event, provenance=provenances.get(event.element_id, event.provenance))
        case Chord():
            notes = tuple(
                replace(note, provenance=provenances.get(note.element_id, note.provenance))
                for note in event.notes
            )
            return Chord(notes=notes)


def keep_decided_bars(
    *, score: Score, previous_score: Score, decided_issue_ids: Collection[IssueId]
) -> Score:
    """Take the voices with a decided duration issue over from the previous score version.

    Args:
        score: The score assembled again. It is not modified.
        previous_score: The version the user last saw.
        decided_issue_ids: The issues the user decided on; others than duration issues are
            ignored.
    """
    kept_score = score
    for issue_id in decided_issue_ids:
        if not is_duration_issue_id(issue_id):
            continue
        _, measure_id, voice_number = issue_id.split(ISSUE_ID_SEPARATOR)
        previous_measure = _find_measure(score=previous_score, measure_id=ElementId(measure_id))
        if previous_measure is None:
            continue
        for voice in previous_measure.voices:
            if voice.voice_number == int(voice_number):
                kept_score = _score_with_voice(
                    score=kept_score, measure_id=previous_measure.element_id, voice=voice
                )
    return kept_score


def is_duration_issue_id(issue_id: IssueId) -> bool:
    """Whether the id is one of the measure duration check."""
    return issue_id.startswith(f"{MEASURE_DURATION_CHECK_NAME}{ISSUE_ID_SEPARATOR}")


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
        replace(
            part,
            measures=tuple(
                replace(
                    measure,
                    voices=tuple(
                        voice if old_voice.voice_number == voice.voice_number else old_voice
                        for old_voice in measure.voices
                    ),
                )
                if measure.element_id == measure_id
                else measure
                for measure in part.measures
            ),
        )
        for part in score.parts
    )
    return replace(score, parts=new_parts)
