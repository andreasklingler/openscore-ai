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
    # Of lines starting in the same bar, `min` keeps the one listed first: the upper part and voice.
    earliest_line = min(sung_lines, key=_first_measure_index_of)
    return _words_of_syllables(earliest_line.syllables)


def _first_measure_index_of(sung_line: _SungLine) -> int:
    return sung_line.first_measure_index


def _sung_lines_of_part(part: Part) -> Iterator[_SungLine]:
    """The sung voice lines of a part, the lowest voice number (the upper voice) first."""
    syllables_by_voice_number: dict[int, list[Lyric]] = {}
    first_measure_by_voice_number: dict[int, int] = {}
    for measure_index, voice_number, syllable in _first_verse_of_part(part):
        first_measure_by_voice_number.setdefault(voice_number, measure_index)
        syllables_by_voice_number.setdefault(voice_number, []).append(syllable)
    for voice_number in sorted(syllables_by_voice_number):
        yield _SungLine(
            first_measure_index=first_measure_by_voice_number[voice_number],
            syllables=tuple(syllables_by_voice_number[voice_number]),
        )


def _first_verse_of_part(part: Part) -> Iterator[tuple[int, int, Lyric]]:
    """Each first-verse syllable with its measure index and voice number, in time order."""
    for measure in part.measures:
        for voice in measure.voices:
            for syllable in _first_verse_of_events(voice.events):
                yield measure.index, voice.voice_number, syllable


def _first_verse_of_events(events: tuple[Event, ...]) -> Iterator[Lyric]:
    for event in events:
        syllable = _first_verse_syllable(event)
        if syllable is not None:
            yield syllable


def _first_verse_syllable(event: Event) -> Lyric | None:
    for lyric in _lyrics_of_event(event):
        if lyric.verse_number == FIRST_VERSE_NUMBER:
            return lyric
    return None


def _lyrics_of_event(event: Event) -> Iterator[Lyric]:
    """The syllables of all verses on a note or on the notes of a chord."""
    for element in notes_and_rests_of_event(event):
        if isinstance(element, Note):
            yield from element.lyrics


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
