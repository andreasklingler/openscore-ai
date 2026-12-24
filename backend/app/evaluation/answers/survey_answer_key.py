"""Read from a MusicXML answer key what the sheet survey should find on the sheet.

Title, composer and performers. MuseScore fills in placeholders where the score properties are
empty, and its part names often hold a key or a size, so both are taken apart here.
"""

import re

from music21 import stream as music21_stream

from app.domain.comparison.survey_comparison import (
    Performer,
    SurveyExpectation,
)
from app.domain.parts.part_labels import (
    singers_in_label,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
)
from app.domain.sheet.sheet_survey import (
    PerformerKind,
)
from app.evaluation.answers.answer_key import (
    first_staves_of_answer_key,
)

_PLACEHOLDER_TEXTS = frozenset(
    {
        "title",
        "untitled",
        "untitled score",
        "composer",
        "composer / arranger",
        "titel",
        "komponist",
        "unbenannte partitur",
    }
)
"""What MuseScore writes where nobody filled in the score properties."""

_TRANSPOSITION = re.compile(
    r"\bin [a-h](?:-flat| flat|[b♭#♯]|s|is|es)?(?!\w)|(?<!\w)(?:b♭|bb|e♭|eb)(?!\w)", re.IGNORECASE
)
"""The key of a transposing instrument, as in `Horn in F` or `B♭ Clarinet`."""

_VOICE_WORDS = frozenset(
    {
        "voice",
        "choir",
        "chor",
        "coro",
        "stimme",
        "baritone",
        "bariton",
        "mezzosopran",
        "mezzo-soprano",
    }
)
"""Names of singers that are none of the four choir voices."""


def survey_expectation_from_answer_key(musicxml_bytes: bytes) -> SurveyExpectation:
    """Read title, composer and performers from an answer key.

    Raises:
        InvalidAnswerKeyError: If the file is not readable MusicXML or has no parts.
    """
    parsed_score, first_staves = first_staves_of_answer_key(musicxml_bytes)
    metadata = parsed_score.metadata
    title = None
    composer = None
    if metadata is not None:
        title = _filled_in_text(metadata.title) or _filled_in_text(metadata.movementName)
        composer = _filled_in_text(metadata.composer)
    performers = tuple(
        performer for staff in first_staves for performer in _performers_of_part(staff)
    )
    return SurveyExpectation(title=title, composer=composer, performers=performers)


def _filled_in_text(text: str | None) -> str | None:
    if text is None or text.strip().casefold() in _PLACEHOLDER_TEXTS:
        return None
    return text


def _performers_of_part(music21_part: music21_stream.Part) -> tuple[Performer, ...]:
    """The part name decides; the instrument set in the file only where the name says nothing."""
    part_name = str(music21_part.partName or "")
    instrument = _instrument_of_name(part_name)
    if instrument is not None:
        return (instrument,)
    singers = singers_in_label(part_name)
    if singers:
        return (PerformerKind.VOICE,) * len(singers)
    if _VOICE_WORDS & set(part_name.casefold().split()):
        return (PerformerKind.VOICE,)
    score_instrument = music21_part.getInstrument(returnDefault=True)
    instrument_name = None if score_instrument is None else score_instrument.instrumentName
    instrument = _instrument_of_name(instrument_name or "")
    if instrument is not None:
        return (instrument,)
    return (PerformerKind.UNKNOWN,)


def _instrument_of_name(name: str) -> Instrument | None:
    if "saxophon" in name.casefold():
        return Instrument.SAXOPHONE
    return instrument_from_label(_TRANSPOSITION.sub(" ", name))
