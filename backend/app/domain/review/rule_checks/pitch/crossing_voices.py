"""Check: two voices of one staff that cross for longer than a beat are suspicious.

Two such pairs exist: voices 1 and 2 of a joint part (for example S/A), and the two parts a
shared staff was split into. The voices of an instrument part may cross freely.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import semitones_above_c0
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.events import Note, notes_and_rests_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceInMeasure

CROSSING_VOICES_CHECK_NAME = "crossing_voices"
CROSSING_VOICES_FINDING_KEY = "crossing"

UPPER_VOICE_NUMBER = 1
LOWER_VOICE_NUMBER = 2
# Each part of a split shared staff holds its one line as its first voice.
SPLIT_PART_VOICE_NUMBER = 1
# 6/8, 9/8 and 12/8 are felt in dotted quarters, three eighths each.
COMPOUND_BEAT_UNIT = 8
COMPOUND_BEAT_GROUP = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoicePairInMeasure:
    """The upper and the lower voice of one staff in one measure."""

    measure: Measure
    upper: TimedVoiceInMeasure
    lower: TimedVoiceInMeasure
    beat_length: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class _Stretch:
    """A time span within a measure, as offsets from its start."""

    start: Fraction
    end: Fraction


def check_crossing_voices(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find measures where the lower voice of a staff sounds above the upper one.

    Only a crossing that lasts longer than one beat without a break is reported, and only
    within a measure. Measures without a time signature are skipped, as their beat is unknown.
    No fix is offered: which of the two voices was misread is not known.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per measure and pair of voices, on the upper voice's measure.
    """
    pairs = [*_joint_part_pairs(context), *_split_staff_pairs(context)]
    return tuple(_crossing_issue(pair.measure) for pair in pairs if _crosses_too_long(pair))


def _joint_part_pairs(context: CheckContext) -> Iterator[_VoicePairInMeasure]:
    """A part that two voice types share has its own upper and lower voice."""
    joint_parts = [views for views in context.part_views if views.part.voice_line_types]
    for part_views in joint_parts:
        yield from _pairs_of_measures(
            part_views=part_views,
            upper_voices=_voices_by_measure(part_views=part_views, voice_number=UPPER_VOICE_NUMBER),
            lower_voices=_voices_by_measure(part_views=part_views, voice_number=LOWER_VOICE_NUMBER),
        )


def _split_staff_pairs(context: CheckContext) -> Iterator[_VoicePairInMeasure]:
    """Of two parts on one staff, the one that comes first in the score is the upper one."""
    views_by_part_id = {views.part.element_id: views for views in context.part_views}
    part_ids_seen: set[ElementId] = set()
    for upper_views in context.part_views:
        part_ids_seen.add(upper_views.part.element_id)
        partner_id = upper_views.part.shares_staff_with
        is_already_paired = partner_id in part_ids_seen
        if partner_id is not None and not is_already_paired:
            yield from _pairs_of_measures(
                part_views=upper_views,
                upper_voices=_voices_by_measure(
                    part_views=upper_views, voice_number=SPLIT_PART_VOICE_NUMBER
                ),
                lower_voices=_voices_by_measure(
                    part_views=views_by_part_id[partner_id], voice_number=SPLIT_PART_VOICE_NUMBER
                ),
            )


def _voices_by_measure(
    *, part_views: PartViews, voice_number: int
) -> dict[int, TimedVoiceInMeasure]:
    voices: dict[int, TimedVoiceInMeasure] = {}
    wanted_lines = [line for line in part_views.voice_lines if line.voice_number == voice_number]
    for voice_line in wanted_lines:
        for voice in voice_line.measures:
            voices[voice.measure_index] = voice
    return voices


def _pairs_of_measures(
    *,
    part_views: PartViews,
    upper_voices: dict[int, TimedVoiceInMeasure],
    lower_voices: dict[int, TimedVoiceInMeasure],
) -> Iterator[_VoicePairInMeasure]:
    for measure in part_views.part.measures:
        upper = upper_voices.get(measure.index)
        lower = lower_voices.get(measure.index)
        time_signature = part_views.signatures_per_measure[measure.index].time_signature
        if upper is not None and lower is not None and time_signature is not None:
            yield _VoicePairInMeasure(
                measure=measure,
                upper=upper,
                lower=lower,
                beat_length=_felt_beat_length(time_signature),
            )


def _felt_beat_length(time_signature: TimeSignature) -> Fraction:
    """One beat as it is counted: a dotted quarter in compound time such as 6/8."""
    is_compound = (
        time_signature.beat_unit == COMPOUND_BEAT_UNIT
        and time_signature.beats > COMPOUND_BEAT_GROUP
        and time_signature.beats % COMPOUND_BEAT_GROUP == 0
    )
    notes_per_beat = COMPOUND_BEAT_GROUP if is_compound else 1
    return Fraction(notes_per_beat, time_signature.beat_unit)


def _crosses_too_long(pair: _VoicePairInMeasure) -> bool:
    return any(
        stretch.end - stretch.start > pair.beat_length
        for stretch in _joined_stretches(_crossed_stretches(pair))
    )


def _crossed_stretches(pair: _VoicePairInMeasure) -> list[_Stretch]:
    """The spans in which a note of each voice sounds and the lower one's is higher."""
    stretches: list[_Stretch] = []
    for upper_event, lower_event in product(pair.upper.events, pair.lower.events):
        stretch = _crossed_stretch(upper_event=upper_event, lower_event=lower_event)
        if stretch is not None:
            stretches.append(stretch)
    return sorted(stretches, key=lambda stretch: stretch.start)


def _crossed_stretch(*, upper_event: TimedEvent, lower_event: TimedEvent) -> _Stretch | None:
    """While both sound, a note of the lower voice above one of the upper voice is a crossing."""
    start = max(upper_event.position.offset, lower_event.position.offset)
    end = min(_end_of(upper_event), _end_of(lower_event))
    upper_heights = _heights(upper_event)
    lower_heights = _heights(lower_event)
    is_sounding_together = start < end and bool(upper_heights) and bool(lower_heights)
    if is_sounding_together and max(lower_heights) > min(upper_heights):
        return _Stretch(start=start, end=end)
    return None


def _joined_stretches(stretches: list[_Stretch]) -> list[_Stretch]:
    """Join spans that follow one another without a break."""
    joined: list[_Stretch] = []
    for stretch in stretches:
        if joined and stretch.start <= joined[-1].end:
            joined[-1] = _Stretch(start=joined[-1].start, end=max(joined[-1].end, stretch.end))
        else:
            joined.append(stretch)
    return joined


def _end_of(timed_event: TimedEvent) -> Fraction:
    return timed_event.position.offset + timed_event.length


def _heights(timed_event: TimedEvent) -> list[int]:
    """The heights of the event's notes; empty for a rest."""
    return [
        semitones_above_c0(element.pitch)
        for element in notes_and_rests_of_event(timed_event.event)
        if isinstance(element, Note)
    ]


def _crossing_issue(measure: Measure) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=CROSSING_VOICES_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=CROSSING_VOICES_FINDING_KEY,
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=CROSSING_VOICES_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=(
            "The lower voice is above the upper voice for more than a beat here. "
            "Please check the pitches of both."
        ),
    )
