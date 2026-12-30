"""Sum up a score for the library: title, composer, first words, voices and instruments."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.library.piece import PieceTexts, ScoreSummary
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.voice_type import VoiceType, voice_type_from_part_name
from app.domain.score.marks.lyrics import FIRST_VERSE_NUMBER, Lyric, Syllabic
from app.domain.score.model.events import Event, Note, notes_and_rests_of_event
from app.domain.score.model.score import Part, Score

FIRST_WORDS_COUNT = 6
_WORD_ENDS = frozenset({Syllabic.SINGLE, Syllabic.END})


@dataclass(frozen=True, slots=True, kw_only=True)
class _SungLine:
    """The first verse of one voice line, and the bar where its words start."""

    first_measure_index: int
    syllables: tuple[Lyric, ...]


def summarize_score(score: Score) -> ScoreSummary:
    """Take from the score what the library shows and searches."""
    texts = PieceTexts(
        title=score.title, composer=score.composer, first_words=_first_words_of_score(score)
    )
    return ScoreSummary(
        texts=texts,
        voice_types=_voice_types_of_score(score),
        instruments=_instruments_of_score(score),
    )


def _voice_types_of_score(score: Score) -> tuple[VoiceType, ...]:
    sung_voice_types: set[VoiceType] = set()
    for part in score.parts:
        sung_voice_types.update(_voice_types_of_part(part))
    return tuple(voice_type for voice_type in VoiceType if voice_type in sung_voice_types)


def _voice_types_of_part(part: Part) -> Iterator[VoiceType]:
    for line_type in part.voice_line_types:
        yield line_type.voice_type
    if part.voice_type is not None:
        yield part.voice_type
    elif part.instrument is None:
        named_voice_type = voice_type_from_part_name(part.name)
        if named_voice_type is not None:
            yield named_voice_type


def _instruments_of_score(score: Score) -> tuple[Instrument, ...]:
    instruments = [part.instrument for part in score.parts if part.instrument is not None]
    return tuple(dict.fromkeys(instruments))


def _first_words_of_score(score: Score) -> str | None:
    """The words of the voice line that starts to sing first; the upper one of two."""
    sung_lines: list[_SungLine] = []
    for part in score.parts:
        sung_lines.extend(_sung_lines_of_part(part))
    if not sung_lines:
        return None
    earliest_line = min(sung_lines, key=_first_measure_index_of)
    return _words_of_syllables(earliest_line.syllables)


def _first_measure_index_of(sung_line: _SungLine) -> int:
    return sung_line.first_measure_index


def _sung_lines_of_part(part: Part) -> Iterator[_SungLine]:
    syllables_by_voice_number: dict[int, list[Lyric]] = {}
    first_measure_by_voice_number: dict[int, int] = {}
    for measure in part.measures:
        for voice in measure.voices:
            for event in voice.events:
                syllable = _first_verse_syllable(event)
                if syllable is None:
                    continue
                first_measure_by_voice_number.setdefault(voice.voice_number, measure.index)
                syllables_by_voice_number.setdefault(voice.voice_number, []).append(syllable)
    for voice_number in sorted(syllables_by_voice_number):
        yield _SungLine(
            first_measure_index=first_measure_by_voice_number[voice_number],
            syllables=tuple(syllables_by_voice_number[voice_number]),
        )


def _first_verse_syllable(event: Event) -> Lyric | None:
    for element in notes_and_rests_of_event(event):
        if isinstance(element, Note):
            for lyric in element.lyrics:
                if lyric.verse_number == FIRST_VERSE_NUMBER:
                    return lyric
    return None


def _words_of_syllables(syllables: tuple[Lyric, ...]) -> str:
    """Join the syllables into the first words, e.g. `Ky`, `ri`, `e` into `Kyrie`."""
    words: list[str] = []
    unfinished_word = ""
    for syllable in syllables:
        unfinished_word += syllable.text
        if syllable.syllabic in _WORD_ENDS:
            words.append(unfinished_word)
            unfinished_word = ""
        if len(words) == FIRST_WORDS_COUNT:
            break
    if unfinished_word:
        words.append(unfinished_word)
    return " ".join(words)
