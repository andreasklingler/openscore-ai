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
        "lebhafter",
        "lento",
        "maestoso",
        "moderato",
        "mosso",
        "mäßig",
        "prestissimo",
        "presto",
        "rall",
        "rallent",
        "rallentando",
        "rasch",
        "rascher",
        "rit",
        "ritard",
        "ritardando",
        "riten",
        "ritenuto",
        "ruhig",
        "ruhiger",
        "schnell",
        "schneller",
        "stringendo",
        "tempo",
        "vivace",
        "vivo",
        "zeitmass",
        "zeitmaß",
        "zügig",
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
    names_a_tempo = any(word in _TEMPO_WORDS for word in words)
    return names_a_tempo or _METRONOME_MARK.search(text) is not None
