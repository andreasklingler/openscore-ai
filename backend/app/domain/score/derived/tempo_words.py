"""Which words over the music set the speed, and so concern every player."""

import re

_TEMPO_WORDS = frozenset(
    {
        "accel",
        "accelerando",
        "adagietto",
        "adagio",
        "allargando",
        "allegretto",
        "allegro",
        "andante",
        "andantino",
        "bewegt",
        "breit",
        "breiter",
        "feierlich",
        "gemessen",
        "getragen",
        "grave",
        "langsam",
        "langsamer",
        "larghetto",
        "largo",
        "lebhaft",
        "lento",
        "maestoso",
        "moderato",
        "mäßig",
        "presto",
        "prestissimo",
        "rall",
        "rallentando",
        "rit",
        "ritard",
        "ritardando",
        "riten",
        "ritenuto",
        "ruhig",
        "schnell",
        "schneller",
        "stringendo",
        "tempo",
        "vivace",
        "vivo",
        "zeitmass",
        "zeitmaß",
    }
)
"""The usual Italian and German tempo words of choir and orchestra sheets."""

_METRONOME_MARK = re.compile(r"=\s*\d")


def is_tempo_text(text: str) -> bool:
    """Words set the speed if one of them is a tempo word, or they give a metronome number.

    Args:
        text: The words as written, e.g. "Andante con moto" or "rit.".
    """
    words = re.findall(r"\w+", text.lower())
    names_a_tempo = not _TEMPO_WORDS.isdisjoint(words)
    return names_a_tempo or _METRONOME_MARK.search(text) is not None
