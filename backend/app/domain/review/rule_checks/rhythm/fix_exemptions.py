"""Which voices that do not fill their measure may well be right as they are.

A pickup bar and the last bar that completes it, a bar split in two, and a stretch read under a
wrong time signature all look like mistakes. No new durations are worked out for them; only an
alternative reading the AI gave is offered.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain

from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.timed_events import TimedVoiceInMeasure, timed_events

MINIMUM_VOICES_TO_DOUBT_A_TIME_SIGNATURE = 4
_MINIMUM_VOICES_OF_A_SPLIT_BAR = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceLength:
    """What one voice of one measure adds up to.

    Attributes:
        measure_index: The measure.
        time_signature: The time signature in force there.
        total: The length of the voice's events.
        rhythm: The lengths of the events in order.
        fills_measure: Whether the voice passes the measure duration check.
    """

    measure_index: int
    time_signature: TimeSignature
    total: Fraction
    rhythm: tuple[Fraction, ...]
    fills_measure: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreLengths:
    """The lengths of every non-empty voice with a time signature, over all parts.

    Attributes:
        voices: One entry per voice and measure.
        last_measure_index: The index of the score's last measure.
    """

    voices: tuple[VoiceLength, ...]
    last_measure_index: int

    def reference_rhythms(self, measure_index: int) -> frozenset[tuple[Fraction, ...]]:
        """The rhythms of the voices that fill this measure."""
        return frozenset(
            voice.rhythm
            for voice in self.voices
            if voice.measure_index == measure_index and voice.fills_measure
        )

    def may_be_right_as_read(self, voice: VoiceLength) -> bool:
        """Tell whether a voice that does not fill its measure may still be read correctly."""
        return self._is_short_on_purpose(voice) or self._is_time_signature_doubtful(
            voice.time_signature
        )

    def _is_short_on_purpose(self, voice: VoiceLength) -> bool:
        """A short bar is meant if every voice stops there and it is first, last or shared."""
        is_short = voice.total < voice.time_signature.measure_length()
        totals = [
            other.total for other in self.voices if other.measure_index == voice.measure_index
        ]
        do_all_stop_together = all(total == voice.total for total in totals)
        is_at_an_end = voice.measure_index in {0, self.last_measure_index}
        is_first_last_or_shared = is_at_an_end or len(totals) >= _MINIMUM_VOICES_OF_A_SPLIT_BAR
        return is_short and do_all_stop_together and is_first_last_or_shared

    def _is_time_signature_doubtful(self, time_signature: TimeSignature) -> bool:
        """More than half of the voices under it do not fill their measure."""
        voices_under_it = [voice for voice in self.voices if voice.time_signature == time_signature]
        if len(voices_under_it) < MINIMUM_VOICES_TO_DOUBT_A_TIME_SIGNATURE:
            return False
        mismatched_count = sum(not voice.fills_measure for voice in voices_under_it)
        return 2 * mismatched_count > len(voices_under_it)


@dataclass(frozen=True, slots=True, kw_only=True)
class TimedMeasureVoice:
    """A voice in one measure with the time signature in force there."""

    voice_in_measure: TimedVoiceInMeasure
    time_signature: TimeSignature


def voices_with_time_signature(score: Score) -> Sequence[TimedMeasureVoice]:
    """Every non-empty, read voice of every part that has a time signature in force."""
    voices: list[TimedMeasureVoice] = []
    for part in score.parts:
        voices.extend(_read_voices_of_part(part))
    return voices


def _read_voices_of_part(part: Part) -> Iterator[TimedMeasureVoice]:
    signatures_per_measure = effective_signatures(part)
    voices = chain.from_iterable(voice_line.measures for voice_line in timed_events(part))
    for voice_in_measure in voices:
        measure = part.measures[voice_in_measure.measure_index]
        time_signature = signatures_per_measure[voice_in_measure.measure_index].time_signature
        is_read = measure.provenance.origin is ProvenanceOrigin.READ
        has_events = bool(voice_in_measure.events)
        if time_signature is not None and is_read and has_events:
            yield TimedMeasureVoice(
                voice_in_measure=voice_in_measure, time_signature=time_signature
            )
