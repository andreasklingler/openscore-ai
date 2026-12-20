"""Read an answer key, the correct transcription of a sheet made by hand in MuseScore.

Besides `app/exporters/music21_export.py`, the one module that imports music21. Only our own
comparison types leave it, so no music21 object spreads.
v1 answer keys hold one part on one staff with one voice of notes and rests; anything else is
rejected with an `InvalidAnswerKeyError` naming the problem.
"""

# music21's streams, iterators and pitch attributes are partly untyped, so pyright strict
# reports every access to them and every value read from them. As in
# app/exporters/music21_export.py, Andreas accepted music21's typing gaps in its adapter modules
# (docs/spec/modules/evaluation.md). Only the rules for unknown types are switched off, only
# here, and only our own typed comparison objects leave the module.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from fractions import Fraction
from xml.etree.ElementTree import ParseError

from music21 import converter as music21_converter
from music21 import note as music21_note
from music21 import stream as music21_stream
from music21.base import Music21Object
from music21.exceptions21 import Music21Exception

from app.domain.score.measure import FIRST_VOICE_NUMBER
from app.domain.score.pitch import Pitch, Step
from app.domain.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedScore,
    ComparedVoiceLine,
)
from app.domain.validation import InvalidDomainValueError

QUARTER_NOTES_PER_WHOLE_NOTE = 4
"""Our lengths count whole notes; music21 counts quarter notes."""

ANSWER_KEY_VOICE_NUMBER = FIRST_VOICE_NUMBER
"""A v1 answer key has one voice, paired with the first voice of the transcription."""


class InvalidAnswerKeyError(Exception):
    """The answer key cannot be read or holds more than v1 compares.

    Only the command-line evaluation reads answer keys, so this error never reaches the API
    and is not an `OpenScoreError`. The runner adds the sheet name to the message.
    """

    def __init__(self, *, message: str) -> None:
        """Create the error.

        Args:
            message: What is wrong, e.g. which measure holds a chord.
        """
        super().__init__(message)
        self.message = message


def compared_score_from_answer_key(musicxml_bytes: bytes) -> ComparedScore:
    """Read a MusicXML answer key into the comparison types.

    A full-measure rest (`<rest measure="yes">`) gets the measure's length. Ties are ignored:
    tied notes stay separate events, as written.

    Args:
        musicxml_bytes: The content of `answer.musicxml`.

    Returns:
        The measure count and the one voice line of the answer key.

    Raises:
        InvalidAnswerKeyError: If the file is not readable MusicXML, or holds more than one
            part or staff, more than one voice in a measure, chords, grace notes, unpitched
            notes, microtones, or values our types cannot hold (an alteration beyond a
            double sharp or flat, an octave outside 0 to 9, a note without length).
    """
    parsed_score = _parse_musicxml(musicxml_bytes)
    part = _only_part(parsed_score)
    measures = list(part.getElementsByClass(music21_stream.Measure))
    events: list[ComparedEvent] = []
    for measure in measures:
        events.extend(_compared_events_of_measure(measure))
    voice_line = ComparedVoiceLine(voice_number=ANSWER_KEY_VOICE_NUMBER, events=tuple(events))
    return ComparedScore(measure_count=len(measures), voice_lines=(voice_line,))


def _parse_musicxml(musicxml_bytes: bytes) -> music21_stream.Score:
    try:
        parsed = music21_converter.parse(musicxml_bytes, format="musicxml")
    except (ParseError, Music21Exception) as error:
        raise InvalidAnswerKeyError(message="the file is not readable MusicXML") from error
    if not isinstance(parsed, music21_stream.Score):
        raise InvalidAnswerKeyError(message="the file does not hold a single score")
    return parsed


def _only_part(parsed_score: music21_stream.Score) -> music21_stream.Part:
    """The one part of the score. music21 reads each staff of a part as a part of its own."""
    parts = list(parsed_score.parts)
    if len(parts) != 1:
        message = f"expected one part on one staff, found {len(parts)} parts or staves"
        raise InvalidAnswerKeyError(message=message)
    return parts[0]


def _compared_events_of_measure(measure: music21_stream.Measure) -> list[ComparedEvent]:
    voice_count = len(measure.voices)
    if voice_count > 1:
        message = f"measure {measure.number} has {voice_count} voices, expected one"
        raise InvalidAnswerKeyError(message=message)
    return [
        _compared_event(element=element, measure=measure)
        for element in measure.recurse().notesAndRests
    ]


def _compared_event(
    *, element: music21_note.GeneralNote, measure: music21_stream.Measure
) -> ComparedEvent:
    """Convert one element, reporting values our types cannot hold as an invalid answer key.

    MusicXML allows values the domain rejects, such as a triple sharp, octave -1 or a note
    without duration. Those are problems of the file, not bugs, so the runner must be able to
    skip the sheet.
    """
    try:
        return _compared_event_of_element(element=element, measure=measure)
    except InvalidDomainValueError as error:
        message = f"measure {measure.number} has a value v1 cannot compare: {error}"
        raise InvalidAnswerKeyError(message=message) from error


def _compared_event_of_element(
    *, element: music21_note.GeneralNote, measure: music21_stream.Measure
) -> ComparedEvent:
    if element.duration.isGrace:
        raise InvalidAnswerKeyError(message=f"measure {measure.number} has a grace note")
    if isinstance(element, music21_note.Note):
        return ComparedEvent(
            kind=ComparedEventKind.NOTE,
            pitch=_pitch_of_note(note=element, measure=measure),
            length=_length_in_whole_notes(element),
        )
    if isinstance(element, music21_note.Rest):
        return ComparedEvent(
            kind=ComparedEventKind.REST,
            pitch=None,
            length=_rest_length(rest=element, measure=measure),
        )
    element_type = type(element).__name__
    message = (
        f"measure {measure.number} holds the unsupported element {element_type}, "
        "expected notes and rests"
    )
    raise InvalidAnswerKeyError(message=message)


def _pitch_of_note(*, note: music21_note.Note, measure: music21_stream.Measure) -> Pitch:
    step = note.pitch.step
    alteration = note.pitch.alter
    # MusicXML requires an octave on every pitch, so the implicit octave is the written one.
    octave = note.pitch.implicitOctave
    if not alteration.is_integer():
        raise InvalidAnswerKeyError(message=f"measure {measure.number} has a microtone")
    return Pitch(step=Step(step), alteration=int(alteration), octave=octave)


def _rest_length(*, rest: music21_note.Rest, measure: music21_stream.Measure) -> Fraction:
    """A full-measure rest lasts the measure's length, whatever its written duration."""
    if rest.fullMeasure is True:
        measure_quarter_length = measure.barDuration.quarterLength
        return Fraction(measure_quarter_length) / QUARTER_NOTES_PER_WHOLE_NOTE
    return _length_in_whole_notes(rest)


def _length_in_whole_notes(element: Music21Object) -> Fraction:
    quarter_length = Fraction(element.quarterLength)
    return quarter_length / QUARTER_NOTES_PER_WHOLE_NOTE
