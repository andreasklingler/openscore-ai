"""Check the words of the score against the part sheets, bar by bar.

A bar of the score without any words takes those of the matched sheet. Where both have words and
they differ, the user decides. Punctuation, capitals and hyphens are not differences. Only the
verses a sheet has are compared, so a one-verse sheet never touches the other verses.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace

from app.domain.part_sheets.comparing.bar_alignment import PartComparison
from app.domain.part_sheets.comparing.comparison import (
    EventPair,
    PairedBar,
    paired_bars_from_scores,
)
from app.domain.review.model.edits.sign_edit_types import SetLyrics
from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.lyrics import Lyric
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Score, part_with_measures

type LyricsByNoteId = Mapping[ElementId, tuple[Lyric, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class WordDifference:
    """A bar whose words the score and a sheet do not agree on.

    Attributes:
        bar: The paired bar.
        score_text: The words of the score in that bar.
        sheet_text: The words of the sheet there.
        edits: What gives the score the words of the sheet; empty when a syllable of the sheet
            has no note in the score to go on.
    """

    bar: PairedBar
    score_text: str
    sheet_text: str
    edits: tuple[SetLyrics, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _SungSyllable:
    """A syllable of a bar, as written and as compared."""

    written_text: str
    verse_number: int
    bare_text: str


def score_with_words_from_sheets(*, score: Score, comparisons: tuple[PartComparison, ...]) -> Score:
    """Fill every bar without words from the first matched sheet that has words for it.

    Args:
        score: The score to fill.
        comparisons: One per confirmed sheet, each with this score.

    Returns:
        The score with the filled bars; the score itself is not changed.
    """
    return fill_words_from_sheets(score=score, comparisons=comparisons).score


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetFill:
    """A score with words from part sheets.

    Attributes:
        score: The filled score.
        bar_ids_by_sheet: The bars each sheet gave words to, by its number within the job.
    """

    score: Score
    bar_ids_by_sheet: Mapping[int, tuple[ElementId, ...]]


def fill_words_from_sheets(*, score: Score, comparisons: tuple[PartComparison, ...]) -> SheetFill:
    """As `score_with_words_from_sheets`, and tell which bars each sheet filled."""
    bar_ids_by_sheet: dict[int, tuple[ElementId, ...]] = {}
    for comparison in comparisons:
        lyrics_by_bar_id = _sheet_lyrics_by_bar_id(replace(comparison, score=score))
        if lyrics_by_bar_id:
            bar_ids_by_sheet[comparison.sheet_source_number] = tuple(lyrics_by_bar_id)
            score = _score_with_bar_lyrics(score=score, lyrics_by_bar_id=lyrics_by_bar_id)
    return SheetFill(score=score, bar_ids_by_sheet=bar_ids_by_sheet)


def _sheet_lyrics_by_bar_id(comparison: PartComparison) -> dict[ElementId, LyricsByNoteId]:
    """What the sheet has to give each bar without words; bars it gives nothing are left out."""
    lyrics_by_bar_id: dict[ElementId, LyricsByNoteId] = {}
    for bar in _bars_without_words(comparison):
        bar_lyrics = _sheet_lyrics_by_note_id(bar)
        if bar_lyrics:
            lyrics_by_bar_id[bar.measure_id] = bar_lyrics
    return lyrics_by_bar_id


def _score_with_bar_lyrics(
    *, score: Score, lyrics_by_bar_id: dict[ElementId, LyricsByNoteId]
) -> Score:
    lyrics_by_note_id: dict[ElementId, tuple[Lyric, ...]] = {}
    for bar_lyrics in lyrics_by_bar_id.values():
        lyrics_by_note_id.update(bar_lyrics)
    return _score_with_lyrics(score=score, lyrics_by_note_id=lyrics_by_note_id)


def _bars_without_words(comparison: PartComparison) -> list[PairedBar]:
    bars = paired_bars_from_scores(comparison)
    return [bar for bar in bars if not _syllables(bar.score_events)]


def _sheet_lyrics_by_note_id(bar: PairedBar) -> dict[ElementId, tuple[Lyric, ...]]:
    """The sheet's words for the score notes that stand opposite a sung note."""
    lyrics_by_note_id: dict[ElementId, tuple[Lyric, ...]] = {}
    for pair in bar.pairs:
        sheet_lyrics = _lyrics_of_event(pair.sheet_event)
        if not sheet_lyrics:
            continue
        for note in notes_of_event(pair.score_event):
            lyrics_by_note_id[note.element_id] = sheet_lyrics
    return lyrics_by_note_id


def word_differences(comparison: PartComparison) -> tuple[WordDifference, ...]:
    """The bars where both have words and they differ."""
    differences: list[WordDifference] = []
    for bar in paired_bars_from_scores(comparison):
        difference = _word_difference_of_bar(bar)
        if difference is not None:
            differences.append(difference)
    return tuple(differences)


def _word_difference_of_bar(bar: PairedBar) -> WordDifference | None:
    """A bar differs in words if both have words and they are not the same.

    Only the verses the sheet has are compared.
    """
    sheet_syllables = _syllables(bar.sheet_events)
    verses = frozenset(syllable.verse_number for syllable in sheet_syllables)
    score_syllables = _syllables(bar.score_events, verses=verses)
    if not score_syllables or not sheet_syllables:
        return None
    if _compared(score_syllables) == _compared(sheet_syllables):
        return None
    return WordDifference(
        bar=bar,
        score_text=_text_of(score_syllables),
        sheet_text=_text_of(sheet_syllables),
        edits=_edits_taking_the_sheet_words(bar=bar, verses=verses),
    )


def _lyrics_of_event(event: Event) -> tuple[Lyric, ...]:
    """The words of a note; of a chord the first of each verse, as the export writes it."""
    lyrics_by_verse: dict[int, Lyric] = {}
    for note in notes_of_event(event):
        for lyric in note.lyrics:
            lyrics_by_verse.setdefault(lyric.verse_number, lyric)
    return tuple(lyrics_by_verse[verse] for verse in sorted(lyrics_by_verse))


def _syllables(
    events: tuple[Event, ...], *, verses: frozenset[int] | None = None
) -> tuple[_SungSyllable, ...]:
    """The syllables of the events, verse by verse; all verses unless `verses` names some."""
    syllables: list[_SungSyllable] = []
    for lyric in _lyrics_of_events(events):
        is_wanted_verse = verses is None or lyric.verse_number in verses
        bare_text = "".join(filter(str.isalnum, lyric.text)).casefold()
        if is_wanted_verse and bare_text:
            syllables.append(
                _SungSyllable(
                    written_text=lyric.text, verse_number=lyric.verse_number, bare_text=bare_text
                )
            )
    return tuple(sorted(syllables, key=lambda syllable: syllable.verse_number))


def _lyrics_of_events(events: tuple[Event, ...]) -> Iterator[Lyric]:
    for event in events:
        yield from _lyrics_of_event(event)


def _compared(syllables: tuple[_SungSyllable, ...]) -> list[tuple[int, str]]:
    return [(syllable.verse_number, syllable.bare_text) for syllable in syllables]


def _text_of(syllables: tuple[_SungSyllable, ...]) -> str:
    return " ".join(syllable.written_text for syllable in syllables)


def _edits_taking_the_sheet_words(
    *, bar: PairedBar, verses: frozenset[int]
) -> tuple[SetLyrics, ...]:
    """One edit per note of the score whose words in these verses are not the sheet's.

    A note with no counterpart on the sheet loses its words of these verses. No edits when a
    syllable of the sheet has no counterpart, because the fix would lose it.
    """
    # A sheet note opposite a rest of the score has no note to go on either.
    paired_sheet_events = tuple(
        pair.sheet_event for pair in bar.pairs if notes_of_event(pair.score_event)
    )
    if len(_syllables(paired_sheet_events)) != len(_syllables(bar.sheet_events)):
        return ()
    pairs_by_score_event = {id(pair.score_event): pair for pair in bar.pairs}
    edits: list[SetLyrics] = []
    for score_event in bar.score_events:
        pair: EventPair | None = pairs_by_score_event.get(id(score_event))
        sheet_lyrics = () if pair is None else _lyrics_of_event(pair.sheet_event)
        for note in notes_of_event(score_event):
            lyrics = _with_verses_replaced(note=note, verses=verses, new_lyrics=sheet_lyrics)
            if lyrics != note.lyrics:
                edits.append(SetLyrics(element_id=note.element_id, lyrics=lyrics))
    return tuple(edits)


def _with_verses_replaced(
    *, note: Note, verses: frozenset[int], new_lyrics: tuple[Lyric, ...]
) -> tuple[Lyric, ...]:
    """The note's words with these verses taken from `new_lyrics`."""
    other_verses = tuple(lyric for lyric in note.lyrics if lyric.verse_number not in verses)
    return tuple(sorted((*other_verses, *new_lyrics), key=lambda lyric: lyric.verse_number))


def _score_with_lyrics(*, score: Score, lyrics_by_note_id: LyricsByNoteId) -> Score:
    """The score with these words on these notes, rebuilt once."""
    parts = tuple(
        part_with_measures(
            part=part,
            measures=tuple(
                _measure_with_lyrics(measure=measure, lyrics_by_note_id=lyrics_by_note_id)
                for measure in part.measures
            ),
        )
        for part in score.parts
    )
    return replace(score, parts=parts)


def _measure_with_lyrics(*, measure: Measure, lyrics_by_note_id: LyricsByNoteId) -> Measure:
    voices = tuple(
        _voice_with_lyrics(voice=voice, lyrics_by_note_id=lyrics_by_note_id)
        for voice in measure.voices
    )
    return replace(measure, voices=voices)


def _voice_with_lyrics(*, voice: Voice, lyrics_by_note_id: LyricsByNoteId) -> Voice:
    events = tuple(
        _event_with_lyrics(event=event, lyrics_by_note_id=lyrics_by_note_id)
        for event in voice.events
    )
    return replace(voice, events=events)


def _event_with_lyrics(*, event: Event, lyrics_by_note_id: LyricsByNoteId) -> Event:
    def sung(note: Note) -> Note:
        lyrics = lyrics_by_note_id.get(note.element_id)
        return note if lyrics is None else replace(note, lyrics=lyrics)

    match event:
        case Note():
            return sung(event)
        case Chord():
            return Chord(notes=tuple(sung(note) for note in event.notes))
        case Rest():
            return event
