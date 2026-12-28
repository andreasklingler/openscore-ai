"""Read the part name printed at a staff's start: which singers it names.

A label such as `S.`, `Ten.`, `Sopran 1` or `S. A.` stands for one singer or for several who
share the staff. Mapping staves to parts compares labels through this, so `S.` and `Sopran` are
the same singer. See part assignment in docs/spec/modules/layout.md. Pure domain code.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.instruments.voice_type import VoiceType, voice_type_from_part_name

_WORD_PATTERN = re.compile(r"[^\s/+&,.\-]+\.?")
_JOINING_WORDS = frozenset({"und", "and", "u"})
_VOICE_LETTERS_PATTERN = re.compile(r"[SATB]{2,4}")
_NUMBERS_BY_WORD: Mapping[str, int] = MappingProxyType(
    {"1": 1, "2": 2, "3": 3, "4": 4, "I": 1, "II": 2, "III": 3, "IV": 4}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LabelSinger:
    """One singer a label names.

    Attributes:
        printed_name: The singer's words as printed, e.g. `S.` or `Sopran 1`.
        voice_type: The choir voice.
        number: The number of the voice, as in `Sopran 2` or `Tenor I`, if printed.
    """

    printed_name: str
    voice_type: VoiceType
    number: int | None = None


class LabelMatch(StrEnum):
    """How two labels compare."""

    SAME = "same"
    SHARED_SINGER = "shared_singer"
    UNDECIDED = "undecided"
    """One of them names no singer and the texts differ; the AI may have misread it."""
    DIFFERENT_SINGERS = "different_singers"


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparableLabel:
    """A printed label made comparable.

    Attributes:
        singers: The singers it names; empty for any other text.
        text: The label in lower case without dots and spaces.
        printed: The label as printed.
    """

    printed: str
    singers: tuple[LabelSinger, ...]
    text: str

    def shares_a_singer_with(self, other: "ComparableLabel") -> bool:
        """Whether one of its singers can be one of the other label's."""
        return any(other.names_singer(singer) for singer in self.singers)

    def names_singer(self, singer: LabelSinger) -> bool:
        """Whether one of its singers can be this singer."""
        return any(
            _can_be_the_same_singer(singer=singer, other_singer=own_singer)
            for own_singer in self.singers
        )


def comparable_label(label: str) -> ComparableLabel:
    """Make a printed label comparable.

    Args:
        label: The label as printed.
    """
    text = "".join(label.lower().replace(".", " ").split())
    return ComparableLabel(printed=label, singers=singers_in_label(label), text=text)


def label_match(*, label: ComparableLabel, other_label: ComparableLabel) -> LabelMatch:
    """Compare two labels by the singers they name. A number that is not printed fits any.

    Args:
        label: One label.
        other_label: The label to compare it with.
    """
    if label.text == other_label.text:
        return LabelMatch.SAME
    if not label.singers or not other_label.singers:
        return LabelMatch.UNDECIDED
    matched_count = sum(other_label.names_singer(singer) for singer in label.singers)
    if matched_count == len(label.singers) == len(other_label.singers):
        return LabelMatch.SAME
    if matched_count:
        return LabelMatch.SHARED_SINGER
    return LabelMatch.DIFFERENT_SINGERS


def _can_be_the_same_singer(*, singer: LabelSinger, other_singer: LabelSinger) -> bool:
    if singer.voice_type is not other_singer.voice_type:
        return False
    if singer.number is None or other_singer.number is None:
        return True
    return singer.number == other_singer.number


def singers_in_label(label: str) -> tuple[LabelSinger, ...]:
    """Return the singers a printed label names, in the printed order.

    Args:
        label: The label as printed, e.g. `S. A.`, `Sopran Alt`, `SA` or `Ten.`.

    Returns:
        One entry per singer, or none when any word of the label is not a choir voice or a
        number of one, such as `Klavier`, `Bariton` or `Coro`.
    """
    singers: list[LabelSinger] = []
    for word in _words_of_label(label):
        bare_word = word.removesuffix(".")
        number = _NUMBERS_BY_WORD.get(bare_word)
        voice_type = voice_type_from_part_name(word)
        if number is not None and singers and singers[-1].number is None:
            singers[-1] = _numbered(singer=singers[-1], word=word, number=number)
        elif voice_type is not None:
            singers.append(LabelSinger(printed_name=word, voice_type=voice_type))
        elif bare_word not in _JOINING_WORDS:
            return ()
    return tuple(singers)


def _words_of_label(label: str) -> list[str]:
    """Split a label into words, and a run of voice letters such as `SATB` into its letters."""
    words: list[str] = []
    for word in _WORD_PATTERN.findall(label):
        bare_word = word.removesuffix(".")
        # `BASS` is made of voice letters too, but is a voice word of its own.
        is_voice_word = voice_type_from_part_name(word) is not None
        if not is_voice_word and _VOICE_LETTERS_PATTERN.fullmatch(bare_word):
            words.extend(bare_word)
        else:
            words.append(word)
    return words


def _numbered(*, singer: LabelSinger, word: str, number: int) -> LabelSinger:
    printed_name = f"{singer.printed_name} {word}"
    return replace(singer, printed_name=printed_name, number=number)
