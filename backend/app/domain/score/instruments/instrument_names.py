"""Recognise an instrument from the name printed at a staff, in English or German.

Choir sheets write their accompaniment as `Klavier`, `Pno.`, `Orgel` and the like. Only a
whole label counts, so `Bass clarinet` is a clarinet and never a bass. The key of a
transposing instrument is written with it: `Trompete in B`, `Es-Klarinette`, `Cl. Bb`.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)

_NAMES_BY_INSTRUMENT: Mapping[Instrument, tuple[str, ...]] = MappingProxyType(
    {
        Instrument.PICCOLO: ("piccolo", "picc"),
        Instrument.FLUTE: ("flute", "flöte", "flöten", "querflöte", "flauto", "fl"),
        Instrument.RECORDER: ("recorder", "blockflöte", "blfl"),
        Instrument.OBOE: ("oboe", "oboen", "ob"),
        Instrument.ENGLISH_HORN: ("english horn", "cor anglais", "englischhorn", "englisch horn"),
        Instrument.CLARINET: ("clarinet", "klarinette", "klarinetten", "clar", "cl", "klar"),
        Instrument.BASS_CLARINET: ("bass clarinet", "bassklarinette", "bass klarinette"),
        Instrument.BASSOON: ("bassoon", "fagott", "fg", "fag", "bsn"),
        Instrument.CONTRABASSOON: ("contrabassoon", "kontrafagott"),
        Instrument.SAXOPHONE: ("saxophone", "saxophon", "sax"),
        Instrument.HORN: ("horn", "hn", "hörner", "hr", "french horn"),
        Instrument.TRUMPET: ("trumpet", "trompete", "trompeten", "trp", "tpt", "trpt", "tromp"),
        Instrument.FLUGELHORN: ("flugelhorn", "flügelhorn", "flh"),
        Instrument.TROMBONE: (
            "trombone",
            "posaune",
            "posaunen",
            "posaun",
            "pos",
            "tbn",
            "trb",
            "tromb",
        ),
        Instrument.EUPHONIUM: ("euphonium", "euph"),
        Instrument.TUBA: ("tuba",),
        Instrument.TIMPANI: ("timpani", "pauken", "pauke", "timp", "pk"),
        Instrument.PERCUSSION: ("percussion", "schlagzeug", "perc", "schlgz"),
        Instrument.HARP: ("harp", "harfe", "hfe", "hf"),
        Instrument.GUITAR: ("guitar", "gitarre", "git", "gtr"),
        Instrument.PIANO: ("piano", "klavier", "pianoforte", "pno", "pf", "klav", "pft"),
        Instrument.HARPSICHORD: ("harpsichord", "cembalo", "cemb"),
        Instrument.ORGAN: ("organ", "orgel", "org", "organo"),
        Instrument.HARMONIUM: ("harmonium",),
        Instrument.CELESTA: ("celesta", "celeste"),
        Instrument.ACCORDION: ("accordion", "akkordeon", "akk"),
        Instrument.VIOLIN: (
            "violin",
            "violine",
            "violinen",
            "violino",
            "geige",
            "vl",
            "vln",
            "vn",
            "viol",
        ),
        Instrument.VIOLA: ("viola", "bratsche", "va", "vla", "br"),
        Instrument.CELLO: ("cello", "violoncello", "vc", "vlc", "vcl"),
        Instrument.DOUBLE_BASS: ("double bass", "contrabass", "kontrabass", "kb", "cb", "db"),
    }
)

_INSTRUMENTS_BY_NAME: Mapping[str, Instrument] = MappingProxyType(
    {name: instrument for instrument, names in _NAMES_BY_INSTRUMENT.items() for name in names}
)

_PART_NUMBER_WORDS = frozenset({"1", "2", "3", "4", "i", "ii", "iii", "iv", "u", "und"})

_WORD_SEPARATORS = re.compile(r"[.,/()+&]")
"""What may stand between the words and part numbers of a label, as in `Hörner 1/2 (F)`."""

_FLAT_KEY = re.compile(r"\b([be])[ -]flat\b")
"""`b flat` or `e-flat`."""


# German names: `B` is B flat and `Es` is E flat.
_KEYS_BY_WORD: Mapping[str, InstrumentKey] = MappingProxyType(
    {
        "c": InstrumentKey.C,
        "d": InstrumentKey.D,
        "es": InstrumentKey.E_FLAT,
        "eb": InstrumentKey.E_FLAT,
        "e": InstrumentKey.E,
        "f": InstrumentKey.F,
        "g": InstrumentKey.G,
        "a": InstrumentKey.A,
        "b": InstrumentKey.B_FLAT,
        "bb": InstrumentKey.B_FLAT,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _LabelWords:
    """The words of a label that name the instrument, and the key written with them."""

    name: str
    key: InstrumentKey | None


def instrument_from_label(label: str) -> Instrument | None:
    """Return the instrument a printed label names, or None.

    Dots, a number of the part and a key are ignored, so `Vl. II` is a violin and
    `Horn in F` a horn.

    Args:
        label: The label as printed, e.g. `Pno.` or `Violine 1`.
    """
    return _INSTRUMENTS_BY_NAME.get(_label_words(label).name)


def instrument_key_from_label(label: str) -> InstrumentKey | None:
    """Return the key written with an instrument's name, or None.

    Args:
        label: The label as printed, e.g. `Trompete in B`.

    Returns:
        The key, also for an instrument that does not transpose; None when the label names no
        key or no instrument.
    """
    words = _label_words(label)
    return words.key if words.name in _INSTRUMENTS_BY_NAME else None


def instrument_key_of_performer(
    instrument: Instrument | None, *, printed_label: str | None
) -> InstrumentKey | None:
    """Return the key a staff's printed label names for who plays it, if an instrument does."""
    if instrument is None or printed_label is None:
        return None
    return instrument_key_from_label(printed_label)


def _label_words(label: str) -> _LabelWords:
    """Split a label into the instrument's name and its key."""
    words = _words_of_label(label)
    if "in" in words[:-1]:
        position = words.index("in")
        key = _KEYS_BY_WORD.get(words[position + 1])
        if key is not None:
            return _LabelWords(name=" ".join(words[:position] + words[position + 2 :]), key=key)
    if words:
        # `B-Trompete`
        first_word, hyphen, rest = words[0].partition("-")
        if hyphen and first_word in _KEYS_BY_WORD:
            name = " ".join([rest, *words[1:]])
            return _LabelWords(name=name, key=_KEYS_BY_WORD[first_word])
    if len(words) > 1:
        # `Horn F`, `Bb Trumpet`
        if words[-1] in _KEYS_BY_WORD:
            return _LabelWords(name=" ".join(words[:-1]), key=_KEYS_BY_WORD[words[-1]])
        if words[0] in _KEYS_BY_WORD:
            return _LabelWords(name=" ".join(words[1:]), key=_KEYS_BY_WORD[words[0]])
    return _LabelWords(name=" ".join(words), key=None)


def _words_of_label(label: str) -> list[str]:
    """The words of a label without part numbers, a flat key written as one word (`bb`)."""
    text = label.lower().replace("\u266d", "b")
    text = _FLAT_KEY.sub(r"\1b", text)
    words = _WORD_SEPARATORS.sub(" ", text).split()
    return [word for word in words if word not in _PART_NUMBER_WORDS and not word.isdigit()]
