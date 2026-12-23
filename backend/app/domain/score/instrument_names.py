"""Recognise an instrument from the name printed at a staff, in English or German.

Choir sheets write their accompaniment as `Klavier`, `Pno.`, `Orgel` and the like. Only a
whole label counts, so `Bass clarinet` is a clarinet and never a bass.
"""

from collections.abc import Mapping
from types import MappingProxyType

from app.domain.score.instrument import Instrument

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
        Instrument.TRUMPET: ("trumpet", "trompete", "trompeten", "trp", "tpt", "trpt"),
        Instrument.FLUGELHORN: ("flugelhorn", "flügelhorn", "flh"),
        Instrument.TROMBONE: ("trombone", "posaune", "posaunen", "pos", "tbn", "trb"),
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

_PART_NUMBER_WORDS = frozenset({"1", "2", "3", "4", "i", "ii", "iii", "iv"})


def instrument_from_label(label: str) -> Instrument | None:
    """Return the instrument a printed label names, or None.

    Dots and a number of the part are ignored, so `Vl. II` is a violin.

    Args:
        label: The label as printed, e.g. `Pno.` or `Violine 1`.
    """
    words = label.lower().replace(".", " ").split()
    name_words = [word for word in words if word not in _PART_NUMBER_WORDS]
    return _INSTRUMENTS_BY_NAME.get(" ".join(name_words))
