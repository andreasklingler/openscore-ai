"""Give each singer of a shared staff a line of their own, before two scores are compared.

A soprano and alto staff can be written as one part with two voices (an answer key from
MuseScore, or a joint "S/A" part of ours) or as two parts (our default). Turning every shared
staff into one compared part per singer makes both spellings equal
(docs/spec/modules/evaluation.md#shared-staves). Pure domain code without I/O.
"""

from collections import Counter
from dataclasses import dataclass, replace

from app.domain.comparison.mark_comparison import (
    ComparedMark,
)
from app.domain.comparison.score_comparison import (
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
)
from app.domain.parts.part_labels import (
    singers_in_label,
)
from app.domain.parts.voice_assignment import (
    SINGERS_ON_A_SHARED_STAFF,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
)

SINGER_VOICE_NUMBERS = (FIRST_VOICE_NUMBER, FIRST_VOICE_NUMBER + 1)
"""The voice numbers of the upper and the lower singer on a shared staff."""

type _VoiceByMeasure = dict[int, ComparedVoiceInMeasure]
"""One voice line's voice in each measure that has one, by measure index."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedScorePair:
    """A transcribed score and its answer key, with one part per singer."""

    transcribed: ComparedScore
    answer_key: ComparedScore


def compared_scores_per_singer(
    *, transcribed: ComparedScore, answer_key: ComparedScore
) -> ComparedScorePair:
    """Replace every part shared by two singers with one part per singer, the upper one first.

    Whether a staff is shared is decided once for both sides, so their parts stay paired: the
    scores are walked in score order, and a part with two voices on one staff is shared when
    its name or its voices say so (see `_is_shared_by_two_singers`), when the part at its
    place on the other side says so, or when reading split that staff into two parts.
    In a measure where only one of the two voices is written, both singers sing it.

    Args:
        transcribed: What the AI read.
        answer_key: The correct transcription.

    Returns:
        Both scores with one part per singer in score order.
    """
    transcribed_walk = _SideWalk(remaining=list(transcribed.parts), singer_parts=[])
    answer_key_walk = _SideWalk(remaining=list(answer_key.parts), singer_parts=[])
    while transcribed_walk.remaining and answer_key_walk.remaining:
        _take_next_staff(transcribed=transcribed_walk, answer_key=answer_key_walk)
    for walk in (transcribed_walk, answer_key_walk):
        while walk.remaining:
            walk.take_part(is_shared=_is_shared_by_two_singers(walk.remaining[0]))
    return ComparedScorePair(
        transcribed=replace(transcribed, parts=tuple(transcribed_walk.singer_parts)),
        answer_key=replace(answer_key, parts=tuple(answer_key_walk.singer_parts)),
    )


def compared_score_per_singer(score: ComparedScore) -> ComparedScore:
    """One part per singer of a score that has nothing to be compared with."""
    nothing = ComparedScore(measure_count=0, parts=())
    return compared_scores_per_singer(transcribed=nothing, answer_key=score).answer_key


@dataclass(slots=True, kw_only=True)
class _SideWalk:
    """One side's parts, moved from `remaining` to `singer_parts` in score order."""

    remaining: list[ComparedPart]
    singer_parts: list[ComparedPart]

    def take_part(self, *, is_shared: bool) -> None:
        """Move the next part over, as one part per singer if it is a shared staff."""
        part = self.remaining.pop(0)
        is_divisible = is_shared and _has_two_voices_on_one_staff(part)
        self.singer_parts.extend(_parts_of_singers(part) if is_divisible else (part,))

    def take_parts(self, *, count: int) -> None:
        """Move the next parts over as they are."""
        self.singer_parts.extend(self.remaining[:count])
        del self.remaining[:count]


def _take_next_staff(*, transcribed: _SideWalk, answer_key: _SideWalk) -> None:
    """Take what stands for the next staff from both sides."""
    ours, theirs = transcribed.remaining[0], answer_key.remaining[0]
    is_ours_two_voiced = _has_two_voices_on_one_staff(ours)
    is_theirs_two_voiced = _has_two_voices_on_one_staff(theirs)
    is_shared = _is_shared_by_two_singers(ours) or _is_shared_by_two_singers(theirs)
    if ours.is_split_half and _stands_for_both_halves(
        transcribed=transcribed, answer_key=answer_key
    ):
        transcribed.take_parts(count=SINGERS_ON_A_SHARED_STAFF)
        answer_key.take_part(is_shared=True)
    elif is_shared and is_ours_two_voiced and not is_theirs_two_voiced:
        transcribed.take_part(is_shared=True)
        answer_key.take_parts(count=SINGERS_ON_A_SHARED_STAFF)
    elif is_shared and is_theirs_two_voiced and not is_ours_two_voiced:
        transcribed.take_parts(count=SINGERS_ON_A_SHARED_STAFF)
        answer_key.take_part(is_shared=True)
    else:
        transcribed.take_part(is_shared=is_shared)
        answer_key.take_part(is_shared=is_shared)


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


def _parts_of_singers(part: ComparedPart) -> tuple[ComparedPart, ...]:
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


def _stands_for_both_halves(*, transcribed: _SideWalk, answer_key: _SideWalk) -> bool:
    """Whether the next answer-key part holds both singers of the staff we split.

    A part of one singer with a short divisi also has two voices. It is named after that singer,
    or the answer key has as many parts left as we do, one for each of ours. This is a guess
    where a name names no singer and one side is missing a part.
    """
    theirs = answer_key.remaining[0]
    return (
        _has_two_voices_on_one_staff(theirs)
        and len(singers_in_label(theirs.name)) != 1
        and len(answer_key.remaining) < len(transcribed.remaining)
    )


def _has_two_voices_on_one_staff(part: ComparedPart) -> bool:
    voice_numbers = sorted(line.voice_number for line in part.voice_lines)
    return part.staff_count == 1 and voice_numbers == list(SINGER_VOICE_NUMBERS)


def _is_shared_by_two_singers(part: ComparedPart) -> bool:
    """Whether the part itself shows two singers, as when reading decides to split a staff."""
    if not _has_two_voices_on_one_staff(part):
        return False
    if len(singers_in_label(part.name)) == SINGERS_ON_A_SHARED_STAFF:
        return True
    voices = [voice for line in part.voice_lines for voice in line.measures]
    measures_with_notes = {voice.measure_index for voice in voices if _has_notes(voice)}
    written_voice_counts = Counter(voice.measure_index for voice in voices if voice.events)
    two_voice_count = sum(
        1
        for measure_index in measures_with_notes
        if written_voice_counts[measure_index] == SINGERS_ON_A_SHARED_STAFF
    )
    return two_voice_count > len(measures_with_notes) / 2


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
