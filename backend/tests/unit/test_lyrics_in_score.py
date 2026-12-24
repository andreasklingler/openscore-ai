from dataclasses import replace

import pytest

from app.domain.review.handling.apply_fix import (
    apply_score_edit,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.marks.lyrics import (
    Lyric,
    Syllabic,
)
from app.domain.score.model.events import (
    Chord,
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)
from app.storage.formats.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
from tests.support.sample_scores import score_with_every_field, two_note_chord

SUNG_SYLLABLE = Lyric(text="ew", syllabic=Syllabic.BEGIN)


def _score_with_a_syllable_on_the_first_note() -> tuple[Score, Note]:
    score = score_with_every_field()
    part = score.parts[0]
    measure = part.measures[0]
    voice = measure.voices[0]
    first_note = next(event for event in voice.events if isinstance(event, Note))
    sung_note = replace(first_note, lyrics=(SUNG_SYLLABLE,))
    events = tuple(sung_note if event is first_note else event for event in voice.events)
    new_voice = replace(voice, events=events)
    new_measure = replace(measure, voices=(new_voice, *measure.voices[1:]))
    new_part = replace(part, measures=(new_measure, *part.measures[1:]))
    return replace(score, parts=(new_part, *score.parts[1:])), sung_note


def test_a_blank_syllable_is_rejected() -> None:
    with pytest.raises(InvalidDomainValueError):
        Lyric(text=" ", syllabic=Syllabic.SINGLE)


def test_a_note_has_one_syllable_per_verse() -> None:
    note = two_note_chord().notes[0]

    with pytest.raises(InvalidDomainValueError):
        replace(note, lyrics=(SUNG_SYLLABLE, SUNG_SYLLABLE))


def test_lyrics_survive_storage() -> None:
    score, _ = _score_with_a_syllable_on_the_first_note()

    stored_score = stored_score_from_score(score)

    assert score_from_stored_score(stored_score) == score


def test_lyrics_are_exported_to_musicxml() -> None:
    score, _ = _score_with_a_syllable_on_the_first_note()

    musicxml = musicxml_from_score(score).decode()

    assert "<syllabic>begin</syllabic>" in musicxml
    assert "<text>ew</text>" in musicxml


def test_a_chord_is_exported_with_one_syllable() -> None:
    score, sung_note = _score_with_a_syllable_on_the_first_note()
    measure = score.parts[0].measures[0]
    voice = measure.voices[0]
    chord = two_note_chord()
    sung_chord = Chord(notes=tuple(replace(note, lyrics=(SUNG_SYLLABLE,)) for note in chord.notes))
    events = tuple(sung_chord if event == sung_note else event for event in voice.events)
    new_measure = replace(measure, voices=(replace(voice, events=events), *measure.voices[1:]))
    part = replace(score.parts[0], measures=(new_measure, *score.parts[0].measures[1:]))

    musicxml = musicxml_from_score(replace(score, parts=(part, *score.parts[1:]))).decode()

    assert musicxml.count("<text>ew</text>") == 1


def test_a_replaced_note_keeps_its_syllable() -> None:
    score, sung_note = _score_with_a_syllable_on_the_first_note()
    edit = ReplaceEvent(
        element_id=sung_note.element_id,
        replacement=NoteReading(pitch=sung_note.pitch, duration=sung_note.duration),
    )

    edited_score = apply_score_edit(score=score, edit=edit)

    edited_events = edited_score.parts[0].measures[0].voices[0].events
    edited_note = next(
        event
        for event in edited_events
        if isinstance(event, Note) and event.element_id == sung_note.element_id
    )
    assert edited_note.lyrics == (SUNG_SYLLABLE,)


@pytest.mark.parametrize(("verse_number", "text"), [(0, "ew"), (1, "e\x0bw")])
def test_a_wrong_verse_number_or_a_control_character_is_rejected(
    verse_number: int, text: str
) -> None:
    with pytest.raises(InvalidDomainValueError):
        Lyric(verse_number=verse_number, text=text, syllabic=Syllabic.SINGLE)


def test_a_chord_is_exported_with_the_syllables_of_all_its_notes_by_verse() -> None:
    score, sung_note = _score_with_a_syllable_on_the_first_note()
    measure = score.parts[0].measures[0]
    voice = measure.voices[0]
    first_note, second_note = two_note_chord().notes
    second_verse = Lyric(verse_number=2, text="zwei", syllabic=Syllabic.SINGLE)
    sung_chord = Chord(
        notes=(
            replace(first_note, lyrics=(second_verse,)),
            replace(second_note, lyrics=(SUNG_SYLLABLE,)),
        )
    )
    events = tuple(sung_chord if event == sung_note else event for event in voice.events)
    new_measure = replace(measure, voices=(replace(voice, events=events), *measure.voices[1:]))
    part = replace(score.parts[0], measures=(new_measure, *score.parts[0].measures[1:]))

    musicxml = musicxml_from_score(replace(score, parts=(part, *score.parts[1:]))).decode()

    assert musicxml.index("<text>ew</text>") < musicxml.index("<text>zwei</text>")
