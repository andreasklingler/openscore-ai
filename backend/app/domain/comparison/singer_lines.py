"""Give each singer of a shared staff a line of their own, before two scores are compared.

A soprano and alto staff can be written as one part with two voices (an answer key from
MuseScore, or a joint "S/A" part of ours) or as two parts (our default). Turning every shared
staff into one compared part per singer makes both spellings equal
(docs/spec/modules/evaluation.md#shared-staves). Pure domain code without I/O.
"""

from collections import Counter
from dataclasses import dataclass, replace

from app.domain.comparison.mark_comparison import ComparedMark
from app.domain.comparison.score_comparison import (
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
)
from app.domain.score.measure import FIRST_VOICE_NUMBER

SINGER_VOICE_NUMBERS = (FIRST_VOICE_NUMBER, FIRST_VOICE_NUMBER + 1)
"""The voice numbers of the upper and the lower singer on a shared staff."""

type _VoiceByMeasure = dict[int, ComparedVoiceInMeasure]
"""One voice line's voice in each measure that has one, by measure index."""


def compared_score_per_singer(score: ComparedScore) -> ComparedScore:
    """Replace every part shared by two singers with one part per singer, the upper one first.

    A part is shared when it is written on one staff and most of its measures with notes hold
    two voices, the same rule by which reading splits a staff. In a measure where only one of
    the two voices is written, both singers sing it. Other parts stay as they are.

    Args:
        score: The compared score of either side.

    Returns:
        The score with one part per singer in score order.
    """
    parts = tuple(
        singer_part for part in score.parts for singer_part in _compared_parts_of_singers(part)
    )
    return replace(score, parts=parts)


@dataclass(frozen=True, slots=True, kw_only=True)
class _SingerVoices:
    """The voices one singer of a shared staff reads, by measure index.

    Attributes:
        voice_number: The singer's own voice number on the staff.
        own: Their own voice in each measure that has one.
        other: The other singer's voice, sung by both where theirs is not written.
    """

    voice_number: int
    own: _VoiceByMeasure
    other: _VoiceByMeasure


def _compared_parts_of_singers(part: ComparedPart) -> tuple[ComparedPart, ...]:
    if not _is_shared_by_two_singers(part):
        return (part,)
    voices_by_number: dict[int, _VoiceByMeasure] = {
        line.voice_number: {voice.measure_index: voice for voice in line.measures}
        for line in part.voice_lines
    }
    upper_number, lower_number = SINGER_VOICE_NUMBERS
    upper_voices = voices_by_number[upper_number]
    lower_voices = voices_by_number[lower_number]
    upper = _SingerVoices(voice_number=upper_number, own=upper_voices, other=lower_voices)
    lower = _SingerVoices(voice_number=lower_number, own=lower_voices, other=upper_voices)
    return (_singer_part(part=part, singer=upper), _singer_part(part=part, singer=lower))


def _is_shared_by_two_singers(part: ComparedPart) -> bool:
    voice_numbers = sorted(line.voice_number for line in part.voice_lines)
    if part.staff_count != 1 or voice_numbers != list(SINGER_VOICE_NUMBERS):
        return False
    voices = [voice for line in part.voice_lines for voice in line.measures]
    measures_with_notes = {voice.measure_index for voice in voices if _has_notes(voice)}
    written_voice_counts = Counter(voice.measure_index for voice in voices if voice.events)
    two_voice_count = sum(
        1
        for measure_index in measures_with_notes
        if written_voice_counts[measure_index] == len(SINGER_VOICE_NUMBERS)
    )
    return two_voice_count * len(SINGER_VOICE_NUMBERS) > len(measures_with_notes)


def _has_notes(voice: ComparedVoiceInMeasure) -> bool:
    return any(event.kind != ComparedEventKind.REST for event in voice.events)


def _singer_part(*, part: ComparedPart, singer: _SingerVoices) -> ComparedPart:
    """Build one singer's part from their voice, filled from the other voice where unwritten."""
    measures: list[ComparedVoiceInMeasure] = []
    marks = [mark for mark in part.marks if mark.voice_number is None]
    for measure_index in sorted(singer.own.keys() | singer.other.keys()):
        own_voice = singer.own.get(measure_index)
        other_voice = singer.other.get(measure_index)
        if own_voice is not None and (own_voice.events or other_voice is None):
            sung_voice, sung_number = own_voice, singer.voice_number
        elif other_voice is not None:
            sung_voice, sung_number = other_voice, _other_singer(singer.voice_number)
        else:
            continue
        measures.append(sung_voice)
        marks.extend(_voice_marks(part=part, measure_index=measure_index, voice_number=sung_number))
    voice_line = ComparedVoiceLine(voice_number=FIRST_VOICE_NUMBER, measures=tuple(measures))
    return ComparedPart(
        name=f"{part.name}, voice {singer.voice_number}",
        voice_lines=(voice_line,),
        marks=tuple(marks),
    )


def _other_singer(voice_number: int) -> int:
    upper, lower = SINGER_VOICE_NUMBERS
    return lower if voice_number == upper else upper


def _voice_marks(
    *, part: ComparedPart, measure_index: int, voice_number: int
) -> list[ComparedMark]:
    """The marks of one voice's notes that start in one measure."""
    return [
        mark
        for mark in part.marks
        if mark.voice_number == voice_number and mark.position.measure_index == measure_index
    ]
