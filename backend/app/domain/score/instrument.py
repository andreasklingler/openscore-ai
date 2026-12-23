"""The instruments a staff or a part can be written for."""

from enum import StrEnum


class Instrument(StrEnum):
    """Common choir accompaniment and orchestra instruments, in the order of a full score.

    A size or tuning that shares its family's name on the sheet (alto recorder, clarinet in A)
    is not an instrument of its own; the printed label keeps the exact name.
    """

    PICCOLO = "piccolo"
    FLUTE = "flute"
    RECORDER = "recorder"
    OBOE = "oboe"
    ENGLISH_HORN = "english_horn"
    CLARINET = "clarinet"
    BASS_CLARINET = "bass_clarinet"
    BASSOON = "bassoon"
    CONTRABASSOON = "contrabassoon"
    SAXOPHONE = "saxophone"
    HORN = "horn"
    TRUMPET = "trumpet"
    FLUGELHORN = "flugelhorn"
    TROMBONE = "trombone"
    EUPHONIUM = "euphonium"
    TUBA = "tuba"
    TIMPANI = "timpani"
    PERCUSSION = "percussion"
    HARP = "harp"
    GUITAR = "guitar"
    PIANO = "piano"
    HARPSICHORD = "harpsichord"
    ORGAN = "organ"
    HARMONIUM = "harmonium"
    CELESTA = "celesta"
    ACCORDION = "accordion"
    VIOLIN = "violin"
    VIOLA = "viola"
    CELLO = "cello"
    DOUBLE_BASS = "double_bass"
    OTHER = "other"
    """An instrument that is recognised as one but is not in this list."""


# One player reads several staves of these, so braced staves of one of them are one part.
# Other braced pairs, such as Violin I and II, are separate players.
GRAND_STAFF_INSTRUMENTS = frozenset(
    {
        Instrument.PIANO,
        Instrument.HARPSICHORD,
        Instrument.ORGAN,
        Instrument.HARMONIUM,
        Instrument.CELESTA,
        Instrument.ACCORDION,
        Instrument.HARP,
    }
)
