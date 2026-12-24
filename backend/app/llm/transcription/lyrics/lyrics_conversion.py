"""Put the words of a lyrics answer on the notes of a converted page.

A syllable for a note that the page does not have, or for a rest, is dropped, so that one
misplaced syllable never loses a page. Pure, without I/O.
"""

from dataclasses import replace
from typing import assert_never

from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.sheet.pages import (
    MultiStaffPage,
    PageMeasure,
    PageStaff,
)
from app.llm.transcription.conversion.page_conversion import (
    measures_standing_for,
)
from app.llm.transcription.lyrics.lyrics_output_schema import (
    LyricsPageOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    staff_outputs_by_system,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
    VoicedStaffOutput,
)

type NotePlace = tuple[int, int]
"""Voice number and event number, both from 1, within one measure."""

type MeasurePlace = tuple[int, int, int]
"""System, staff and measure number, each from 1, as the AI counts them."""

type LyricsByNote = dict[NotePlace, dict[int, Lyric]]
"""The syllable of each verse, by the note it is sung on."""

HYPHEN = "-"
DASH_VARIANTS = str.maketrans(dict.fromkeys("\u2010\u2011\u2012\u2013\u2014", HYPHEN))
"""Dashes the model may write for a hyphen."""
EXTENDER_LINE = "_"


def page_with_lyrics(
    *, page: MultiStaffPage, notes: VoicedPageOutput, lyrics: LyricsPageOutput
) -> MultiStaffPage:
    """Return the page with the words on its notes.

    Args:
        page: The page converted from `notes`.
        notes: The reading of the notes, which the words were read for.
        lyrics: The words read on the page.
    """
    lyrics_by_measure = _lyrics_by_measure(lyrics)
    systems = tuple(
        replace(
            system,
            staves=tuple(
                _staff_with_lyrics(
                    staff=staff, staff_output=staff_output, lyrics_by_measure=lyrics_by_measure
                )
                for staff, staff_output in zip(system.staves, staff_outputs, strict=True)
            ),
        )
        for system, staff_outputs in zip(
            page.systems, staff_outputs_by_system(staves=notes.staves), strict=True
        )
    )
    return replace(page, systems=systems)


def lyric_from_text(*, text: str, verse_number: int) -> Lyric | None:
    """Convert one written syllable; its hyphens say where it stands in its word.

    Returns:
        The lyric, or `None` if nothing is left to sing.
    """
    hyphenated_text = text.translate(DASH_VARIANTS).replace(EXTENDER_LINE, "")
    printable_text = "".join(filter(str.isprintable, hyphenated_text)).strip()
    syllable = printable_text.strip(HYPHEN).strip()
    if not syllable:
        return None
    continues_a_word = printable_text.startswith(HYPHEN)
    goes_on = printable_text.endswith(HYPHEN)
    match (continues_a_word, goes_on):
        case (False, False):
            syllabic = Syllabic.SINGLE
        case (False, True):
            syllabic = Syllabic.BEGIN
        case (True, True):
            syllabic = Syllabic.MIDDLE
        case (True, False):
            syllabic = Syllabic.END
    return Lyric(verse_number=verse_number, text=syllable, syllabic=syllabic)


def _lyrics_by_measure(lyrics: LyricsPageOutput) -> dict[MeasurePlace, LyricsByNote]:
    """Sort the syllables by where they are sung; the first one for a note and verse wins."""
    lyrics_by_measure: dict[MeasurePlace, LyricsByNote] = {}
    for measure in lyrics.measures:
        place = (measure.system_number, measure.staff_number, measure.measure_number)
        lyrics_by_note = lyrics_by_measure.setdefault(place, {})
        for syllable in measure.syllables:
            lyric = lyric_from_text(text=syllable.text, verse_number=measure.verse_number)
            if lyric is None:
                continue
            for voice_number in measure.voice_numbers:
                verses = lyrics_by_note.setdefault((voice_number, syllable.event_number), {})
                verses.setdefault(lyric.verse_number, lyric)
    return lyrics_by_measure


def _staff_with_lyrics(
    *,
    staff: PageStaff,
    staff_output: VoicedStaffOutput,
    lyrics_by_measure: dict[MeasurePlace, LyricsByNote],
) -> PageStaff:
    """Put the words of each read measure on its page measure; padded measures have none."""
    measures = list(staff.measures)
    page_index = 0
    for measure_number, measure_output in enumerate(staff_output.measures, start=1):
        place = (staff_output.system_number, staff_output.staff_number, measure_number)
        lyrics_by_note = lyrics_by_measure.get(place)
        if lyrics_by_note is not None:
            measures[page_index] = _measure_with_lyrics(
                measure=measures[page_index], lyrics_by_note=lyrics_by_note
            )
        page_index += len(measures_standing_for(measure_output=measure_output))
    return replace(staff, measures=tuple(measures))


def _measure_with_lyrics(*, measure: PageMeasure, lyrics_by_note: LyricsByNote) -> PageMeasure:
    voices = tuple(
        _voice_with_lyrics(voice=voice, lyrics_by_note=lyrics_by_note) for voice in measure.voices
    )
    return replace(measure, voices=voices)


def _voice_with_lyrics(*, voice: Voice, lyrics_by_note: LyricsByNote) -> Voice:
    events = tuple(
        _event_with_lyrics(
            event=event, verses=lyrics_by_note.get((voice.voice_number, event_number), {})
        )
        for event_number, event in enumerate(voice.events, start=1)
    )
    return replace(voice, events=events)


def _event_with_lyrics(*, event: Event, verses: dict[int, Lyric]) -> Event:
    """Put the syllables on a note, or on every note of a chord. A rest is not sung."""
    if not verses:
        return event
    lyrics = tuple(verses[verse_number] for verse_number in sorted(verses))
    match event:
        case Note():
            return replace(event, lyrics=lyrics)
        case Chord():
            return Chord(notes=tuple(replace(note, lyrics=lyrics) for note in event.notes))
        case Rest():
            return event
        case _:
            assert_never(event)
