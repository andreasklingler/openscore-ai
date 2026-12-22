"""Read an answer key, the correct transcription of a sheet made by hand in MuseScore.

With `answer_key_marks.py` and the music21 exporter modules in `app/exporters/`, it imports
music21. Only our own comparison types leave it, so no music21 object spreads.
Answer keys hold one or more parts of notes, chords and rests, each on one or more staves with
up to two voices per staff; anything else is rejected with an `InvalidAnswerKeyError` naming the
problem.
"""

# music21's streams, iterators and pitch attributes are partly untyped, so pyright strict
# reports every access to them and every value read from them. As in
# app/exporters/music21_export.py, Andreas accepted music21's typing gaps in its adapter modules
# (docs/spec/modules/evaluation.md). Only the rules for unknown types are switched off, only
# here, and only our own typed comparison objects leave the module.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby
from xml.etree.ElementTree import ParseError

from music21 import chord as music21_chord
from music21 import converter as music21_converter
from music21 import note as music21_note
from music21 import stream as music21_stream
from music21.base import Music21Object
from music21.exceptions21 import Music21Exception

from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
)
from app.domain.comparison.survey_comparison import Performer, SurveyExpectation
from app.domain.parts.part_labels import singers_in_label
from app.domain.parts.voice_assignment import VOICES_READ_PER_STAFF
from app.domain.score.duration import QUARTER_NOTES_PER_WHOLE_NOTE
from app.domain.score.instrument_names import instrument_from_label
from app.domain.score.measure import FIRST_VOICE_NUMBER
from app.domain.score.pitch import Pitch, Step
from app.domain.validation import InvalidDomainValueError
from app.evaluation.answer_key_marks import (
    AnswerKeyStaff,
    compared_marks_of_answer_key_part,
)

_PART_STAFF_ID_SEPARATOR = "-Staff"
"""music21 names the staves of one multi-staff part `<part id>-Staff1`, `-Staff2`, ..."""

UNNAMED_PART_NAME = ""
"""The name of an answer-key part without a part name."""


class InvalidAnswerKeyError(Exception):
    """The answer key cannot be read or holds more than the evaluation compares.

    Only the command-line evaluation reads answer keys, so this error never reaches the API
    and is not an `OpenScoreError`. The runner adds the sheet name to the message.
    """

    def __init__(self, *, message: str) -> None:
        """Create the error.

        Args:
            message: What is wrong, e.g. which measure has too many voices.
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
        The measure count and the parts in score order, each with its voice lines.

    Raises:
        InvalidAnswerKeyError: If the file is not readable MusicXML, has no parts, has staves
            with different measure counts, more than two voices on a staff, grace notes,
            unpitched notes, microtones, or values our types cannot hold (an alteration
            beyond a double sharp or flat, an octave outside 0 to 9, a note without length).
    """
    parsed_score = _parse_musicxml(musicxml_bytes)
    answer_key_parts = _answer_key_parts(parsed_score)
    measure_count = _common_measure_count(answer_key_parts)
    compared_parts = tuple(_compared_part(answer_key_part) for answer_key_part in answer_key_parts)
    return ComparedScore(measure_count=measure_count, parts=compared_parts)


def survey_expectation_from_answer_key(musicxml_bytes: bytes) -> SurveyExpectation:
    """Read what the sheet survey should find: title, composer and performers.

    A part is one instrument when its name, or else its instrument's name, names one. Otherwise
    it is a voice, or two voices when the name names two singers.

    Raises:
        InvalidAnswerKeyError: If the file is not readable MusicXML or has no parts.
    """
    parsed_score = _parse_musicxml(musicxml_bytes)
    metadata = parsed_score.metadata
    performers = tuple(
        performer
        for answer_key_part in _answer_key_parts(parsed_score)
        for performer in _performers_of_part(answer_key_part.staves[0].music21_part)
    )
    return SurveyExpectation(
        title=None if metadata is None else metadata.title,
        composer=None if metadata is None else metadata.composer,
        performers=performers,
    )


def _performers_of_part(music21_part: music21_stream.Part) -> tuple[Performer, ...]:
    part_name = _part_name(music21_part)
    score_instrument = music21_part.getInstrument(returnDefault=True)
    instrument_name = None if score_instrument is None else score_instrument.instrumentName
    instrument = instrument_from_label(part_name) or instrument_from_label(instrument_name or "")
    if instrument is not None:
        return (instrument,)
    singer_count = max(1, len(singers_in_label(part_name)))
    return (None,) * singer_count


@dataclass(frozen=True, slots=True, kw_only=True)
class _AnswerKeyPart:
    """One part of the file, with its staves from the top."""

    staves: tuple[AnswerKeyStaff, ...]


def _parse_musicxml(musicxml_bytes: bytes) -> music21_stream.Score:
    try:
        parsed = music21_converter.parse(musicxml_bytes, format="musicxml")
    except (ParseError, Music21Exception) as error:
        raise InvalidAnswerKeyError(message="the file is not readable MusicXML") from error
    if not isinstance(parsed, music21_stream.Score):
        raise InvalidAnswerKeyError(message="the file does not hold a single score")
    return parsed


def _answer_key_parts(parsed_score: music21_stream.Score) -> list[_AnswerKeyPart]:
    """The parts of the score. music21 reads each staff of a multi-staff part as a `PartStaff`."""
    music21_parts = list(parsed_score.parts)
    if not music21_parts:
        raise InvalidAnswerKeyError(message="the file holds no part")
    answer_key_parts: list[_AnswerKeyPart] = []
    for _, staves_of_part in groupby(music21_parts, key=_part_key):
        staves = tuple(
            AnswerKeyStaff(
                music21_part=music21_part,
                measures=list(music21_part.getElementsByClass(music21_stream.Measure)),
            )
            for music21_part in staves_of_part
        )
        answer_key_parts.append(_AnswerKeyPart(staves=staves))
    return answer_key_parts


def _part_key(music21_part: music21_stream.Part) -> str:
    """What the staves of one part have in common; every other part is its own.

    music21 may name a part after its `<part-name>`, so two parts can share an id.
    """
    if not isinstance(music21_part, music21_stream.PartStaff):
        return str(id(music21_part))
    part_id = str(music21_part.id)
    return part_id.rpartition(_PART_STAFF_ID_SEPARATOR)[0]


def _common_measure_count(answer_key_parts: list[_AnswerKeyPart]) -> int:
    """The measure count all parts share; parts are compared measure by measure."""
    measure_counts = [
        len(staff.measures)
        for answer_key_part in answer_key_parts
        for staff in answer_key_part.staves
    ]
    if len(set(measure_counts)) != 1:
        message = f"the parts have different measure counts: {measure_counts}"
        raise InvalidAnswerKeyError(message=message)
    return measure_counts[0]


def _compared_part(answer_key_part: _AnswerKeyPart) -> ComparedPart:
    voices = _read_voices(answer_key_part)
    voice_lines = tuple(
        _compared_voice_line(voice_number=voice_number, events_by_measure=events_by_measure)
        for voice_number, events_by_measure in sorted(voices.events_by_voice.items())
    )
    marks = compared_marks_of_answer_key_part(
        staves=answer_key_part.staves,
        voice_numbers_by_element=voices.voice_numbers_by_element,
    )
    return ComparedPart(
        name=_part_name(answer_key_part.staves[0].music21_part),
        voice_lines=voice_lines,
        marks=marks,
        staff_count=len(answer_key_part.staves),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadVoices:
    """The voices of one part.

    Attributes:
        events_by_voice: Per voice number, the events of each measure that has the voice.
        voice_numbers_by_element: The voice number of each note, chord and rest, by `id()`.
    """

    events_by_voice: dict[int, dict[int, tuple[ComparedEvent, ...]]]
    voice_numbers_by_element: dict[int, int]


def _read_voices(answer_key_part: _AnswerKeyPart) -> _ReadVoices:
    voices = _ReadVoices(events_by_voice={}, voice_numbers_by_element={})
    for staff_index, staff in enumerate(answer_key_part.staves):
        for measure_index, measure in enumerate(staff.measures):
            for voice_number, voice in _voices_of_measure(measure=measure, staff_index=staff_index):
                elements = _written_elements(voice)
                voices.voice_numbers_by_element.update(
                    {id(element): voice_number for element in elements}
                )
                voices.events_by_voice.setdefault(voice_number, {})[measure_index] = tuple(
                    _compared_event(element=element, measure=measure) for element in elements
                )
    return voices


def _voices_of_measure(
    *, measure: music21_stream.Measure, staff_index: int
) -> list[tuple[int, music21_stream.Stream[Music21Object]]]:
    """The voices of one staff's measure with their voice numbers in the part.

    A measure with one voice has no voice streams in music21. The numbers in the file differ
    between programs (MuseScore numbers the second staff from 5), so only their order counts.
    """
    voices: list[music21_stream.Stream[Music21Object]] = sorted(
        measure.voices, key=lambda voice: str(voice.id)
    )
    if not voices:
        voices = [measure]
    if len(voices) > VOICES_READ_PER_STAFF:
        message = (
            f"measure {measure.number} has {len(voices)} voices on one staff, "
            f"expected at most {VOICES_READ_PER_STAFF}"
        )
        raise InvalidAnswerKeyError(message=message)
    first_voice_number = staff_index * VOICES_READ_PER_STAFF + FIRST_VOICE_NUMBER
    return [(first_voice_number + ordinal, voice) for ordinal, voice in enumerate(voices)]


def _written_elements(
    voice: music21_stream.Stream[Music21Object],
) -> list[music21_note.GeneralNote]:
    """The notes, chords and rests of a voice, without hidden rests.

    A hidden rest only fills the time of a staff with nothing to read, as our own export writes
    for a staff without a voice.
    """
    return [
        element
        for element in voice.recurse().notesAndRests
        if not (isinstance(element, music21_note.Rest) and element.style.hideObjectOnPrint)
    ]


def _compared_voice_line(
    *, voice_number: int, events_by_measure: dict[int, tuple[ComparedEvent, ...]]
) -> ComparedVoiceLine:
    measures = tuple(
        ComparedVoiceInMeasure(measure_index=measure_index, events=events)
        for measure_index, events in sorted(events_by_measure.items())
    )
    return ComparedVoiceLine(voice_number=voice_number, measures=measures)


def _part_name(music21_part: music21_stream.Part) -> str:
    part_name = music21_part.partName
    if part_name is None:
        return UNNAMED_PART_NAME
    return str(part_name)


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
    # An exact type check: chord symbols are a subclass of `Chord` and are not notes.
    if type(element) is music21_chord.Chord:
        return ComparedEvent(
            kind=ComparedEventKind.CHORD,
            pitch=None,
            length=_length_in_whole_notes(element),
            chord_pitches=frozenset(
                _pitch_of_note(note=note, measure=measure) for note in element.notes
            ),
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
        "expected notes, chords and rests"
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
