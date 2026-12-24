import pytest

from app.domain.parts.part_labels import (
    LabelSinger,
    singers_in_label,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)


@pytest.mark.parametrize("label", ["S. A.", "S.A.", "S/A", "SA", "Sopran Alt", "Sopran und Alt"])
def test_combined_label_names_both_singers(label: str) -> None:
    singers = singers_in_label(label)

    assert [singer.voice_type for singer in singers] == [VoiceType.SOPRANO, VoiceType.ALTO]


@pytest.mark.parametrize(
    ("label", "printed_name", "number"),
    [("Sopran 2", "Sopran 2", 2), ("Tenor I", "Tenor I", 1), ("Ten.", "Ten.", None)],
)
def test_single_singer_keeps_the_printed_words(
    label: str, printed_name: str, number: int | None
) -> None:
    (singer,) = singers_in_label(label)

    assert (singer.printed_name, singer.number) == (printed_name, number)


def test_printed_names_of_a_combined_label_are_its_words() -> None:
    singers = singers_in_label("T. B.")

    assert singers == (
        LabelSinger(printed_name="T.", voice_type=VoiceType.TENOR),
        LabelSinger(printed_name="B.", voice_type=VoiceType.BASS),
    )


@pytest.mark.parametrize("label", ["Klavier", "Bariton", "Bass clarinet", "2", ""])
def test_other_text_names_no_singer(label: str) -> None:
    assert singers_in_label(label) == ()


@pytest.mark.parametrize(
    ("label", "voice_type"),
    [
        ("BASS", VoiceType.BASS),
        ("BAS", VoiceType.BASS),
        ("Bas.", VoiceType.BASS),
        ("ALT", VoiceType.ALTO),
        ("Sop.", VoiceType.SOPRANO),
        ("Sopr.", VoiceType.SOPRANO),
    ],
)
def test_voice_word_is_not_split_into_voice_letters(label: str, voice_type: VoiceType) -> None:
    (singer,) = singers_in_label(label)

    assert singer.voice_type is voice_type
