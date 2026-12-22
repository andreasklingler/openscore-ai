"""Read the part name printed at a staff's start: which singers it names.

A label such as `S.`, `Ten.`, `Sopran 1` or `S. A.` stands for one singer or for several who
share the staff. Mapping staves to parts compares labels through this, so `S.` and `Sopran` are
the same singer. See part assignment in docs/spec/modules/layout.md. Pure domain code.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from app.domain.score.voice_type import VoiceType, voice_type_from_part_name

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
        if _VOICE_LETTERS_PATTERN.fullmatch(bare_word):
            words.extend(bare_word)
        else:
            words.append(word)
    return words


def _numbered(*, singer: LabelSinger, word: str, number: int) -> LabelSinger:
    printed_name = f"{singer.printed_name} {word}"
    return replace(singer, printed_name=printed_name, number=number)
