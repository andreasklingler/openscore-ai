import pytest

from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
)
from app.domain.score.model.events import (
    notes_of_event,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    multi_staff_page_from_voiced_output,
)
from app.llm.transcription.lyrics.lyrics_conversion import (
    lyric_from_text,
    page_with_lyrics,
)
from app.llm.transcription.lyrics.lyrics_output_schema import (
    LyricsPageOutput,
)
from app.llm.transcription.lyrics.lyrics_request import (
    SungPage,
    lyrics_prompt_addition,
)
from tests.unit.llm.transcription.sample_outputs import sample_note_output, sample_rest_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_voice_measure_output,
    sample_voiced_page_output,
    validated_voiced,
)


def _lyrics(*, syllables: list[tuple[int, str]], measure_number: int = 1) -> LyricsPageOutput:
    return LyricsPageOutput.model_validate(
        {
            "measures": [
                {
                    "system_number": 1,
                    "staff_number": 1,
                    "measure_number": measure_number,
                    "voice_numbers": [1],
                    "verse_number": 1,
                    "syllables": [
                        {"event_number": number, "text": text} for number, text in syllables
                    ],
                }
            ]
        }
    )


def _lyrics_of_first_measure(lyrics: LyricsPageOutput) -> list[tuple[Lyric, ...]]:
    notes = validated_voiced(
        sample_voiced_page_output(
            measures=[
                sample_one_voice_measure_output(events=[sample_note_output(), sample_note_output()])
            ]
        )
    )
    page = multi_staff_page_from_voiced_output(output=notes, page_number=1)
    sung_page = page_with_lyrics(page=page, notes=notes, lyrics=lyrics)
    events = sung_page.systems[0].staves[0].measures[0].voices[0].events
    return [note.lyrics for event in events for note in notes_of_event(event)]


@pytest.mark.parametrize(
    ("text", "syllable", "syllabic"),
    [
        ("Herr,", "Herr,", Syllabic.SINGLE),
        ("Ge-", "Ge", Syllabic.BEGIN),
        ("-lüb-", "lüb", Syllabic.MIDDLE),
        ("-de", "de", Syllabic.END),
        ("Ge\u2013", "Ge", Syllabic.BEGIN),
        ("de_", "de", Syllabic.SINGLE),
    ],
)
def test_the_hyphens_say_where_a_syllable_stands(
    text: str, syllable: str, syllabic: Syllabic
) -> None:
    lyric = lyric_from_text(text=text, verse_number=1)

    assert lyric == Lyric(text=syllable, syllabic=syllabic)


def test_a_lone_hyphen_is_no_syllable() -> None:
    assert lyric_from_text(text=" - ", verse_number=1) is None


def test_syllables_go_on_their_notes() -> None:
    lyrics = _lyrics(syllables=[(1, "ew-"), (2, "-ge")])

    assert _lyrics_of_first_measure(lyrics) == [
        (Lyric(text="ew", syllabic=Syllabic.BEGIN),),
        (Lyric(text="ge", syllabic=Syllabic.END),),
    ]


@pytest.mark.parametrize(("event_number", "measure_number"), [(9, 1), (1, 9)])
def test_a_syllable_without_a_note_is_dropped(event_number: int, measure_number: int) -> None:
    lyrics = _lyrics(syllables=[(event_number, "Herr")], measure_number=measure_number)

    assert _lyrics_of_first_measure(lyrics) == [(), ()]


def test_the_call_names_the_language_and_lists_the_notes() -> None:
    notes = validated_voiced(sample_voiced_page_output(measures=[]))
    sung_page = SungPage(
        image_hash=content_hash_of_bytes(b"page"),
        notes=notes,
        lyrics_language=LyricsLanguage.LATIN,
    )

    addition = lyrics_prompt_addition(sung_page)

    assert addition.startswith("The words are in latin.")
    assert "system_number 1, staff_number 1" in addition


def test_words_after_a_multi_measure_rest_land_in_their_measure() -> None:
    rest = sample_one_voice_measure_output(
        events=[{**sample_rest_output(), "is_full_measure": True}]
    )
    rest["multi_measure_rest_count"] = 3
    sung = sample_one_voice_measure_output(events=[sample_note_output()])
    notes = validated_voiced(sample_voiced_page_output(measures=[rest, sung]))
    page = multi_staff_page_from_voiced_output(output=notes, page_number=1)
    lyrics = _lyrics(syllables=[(1, "Herr")], measure_number=2)

    sung_page = page_with_lyrics(page=page, notes=notes, lyrics=lyrics)

    measures = sung_page.systems[0].staves[0].measures
    (note,) = notes_of_event(measures[3].voices[0].events[0])
    assert [lyric.text for lyric in note.lyrics] == ["Herr"]
