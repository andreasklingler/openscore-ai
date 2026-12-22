"""Turn the validated AI output with voices and chords (schema 4) into a `MultiStaffPage`.

Not live yet: WP72 switches the app over. Staff k still gets the part id `Pk`; WP70 takes the
ids from the part assignment instead. Pure, without I/O. See conversion and assembly in
docs/spec/modules/transcription.md.
"""

from typing import assert_never

from app.domain.pages import MultiStaffPage, PageMeasure
from app.domain.score.duration import Duration
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Chord, Event, Note
from app.domain.score.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.score.pitch import semitones_above_c0
from app.domain.score.signatures import FIRST_STAFF_NUMBER
from app.llm.transcription.measure_column_layout import (
    ReadPage,
    page_systems_from_read_page,
    read_staff_from_output,
)
from app.llm.transcription.multi_staff_output_schema import staff_outputs_by_system
from app.llm.transcription.multi_staff_page_conversion import page_metadata_from_output
from app.llm.transcription.output_schema import NoteOutput, RestOutput
from app.llm.transcription.page_conversion import (
    FIRST_NUMBER_ON_PAGE,
    MeasureContents,
    MeasureOnPage,
    event_from_output,
    event_provenance_from_output,
    page_measure_with_voices,
    pitch_from_text,
)
from app.llm.transcription.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoiceOutput,
)


def multi_staff_page_from_voiced_output(
    *, output: VoicedPageOutput, page_number: int
) -> MultiStaffPage:
    """Convert the AI output for one page into a `MultiStaffPage`.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.

    Returns:
        The page with its systems from top to bottom; a staff's measures hold its voices.
    """
    read_page = ReadPage(
        page_number=page_number,
        systems=tuple(
            tuple(
                read_staff_from_output(
                    staff_output=staff_output, measure_outputs=staff_output.measures
                )
                for staff_output in staff_outputs
            )
            for staff_outputs in staff_outputs_by_system(staves=output.staves)
        ),
    )
    return MultiStaffPage(
        page_number=page_number,
        metadata=page_metadata_from_output(output=output),
        systems=page_systems_from_read_page(
            read_page=read_page, convert_measure=_page_measure_from_voiced_output
        ),
    )


def _page_measure_from_voiced_output(
    *, measure_output: VoicedMeasureOutput, measure_on_page: MeasureOnPage
) -> PageMeasure:
    """Convert one measure; a measure without any voice gets an empty voice 1."""
    voices = tuple(
        _voice_from_output(voice_output=voice_output, measure_on_page=measure_on_page)
        for voice_output in sorted(measure_output.voices, key=lambda voice: voice.voice_number)
    )
    if not voices:
        voices = (
            Voice(voice_number=FIRST_VOICE_NUMBER, staff_number=FIRST_STAFF_NUMBER, events=()),
        )
    contents = MeasureContents(voices=voices, measure_on_page=measure_on_page)
    return page_measure_with_voices(measure_output=measure_output, contents=contents)


def _voice_from_output(*, voice_output: VoiceOutput, measure_on_page: MeasureOnPage) -> Voice:
    """Convert the events of one voice, giving each its id in that voice."""
    events: list[Event] = []
    for event_number, event_output in enumerate(voice_output.events, start=FIRST_NUMBER_ON_PAGE):
        event_id = element_id_from_text(
            f"{measure_on_page.element_id}-v{voice_output.voice_number}-e{event_number}"
        )
        event = _event_from_voiced_output(
            event_output=event_output, event_id=event_id, measure_on_page=measure_on_page
        )
        events.append(event)
    return Voice(
        voice_number=voice_output.voice_number,
        staff_number=FIRST_STAFF_NUMBER,
        events=tuple(events),
    )


def _event_from_voiced_output(
    *, event_output: VoicedEventOutput, event_id: ElementId, measure_on_page: MeasureOnPage
) -> Event:
    """Convert one note, rest or chord."""
    match event_output:
        case NoteOutput() | RestOutput():
            provenance = event_provenance_from_output(
                event_output=event_output, measure_on_page=measure_on_page
            )
            return event_from_output(
                event_output=event_output, event_id=event_id, provenance=provenance
            )
        case ChordOutput():
            return _chord_from_output(
                chord_output=event_output, event_id=event_id, measure_on_page=measure_on_page
            )
        case _:
            assert_never(event_output)


def _chord_from_output(
    *, chord_output: ChordOutput, event_id: ElementId, measure_on_page: MeasureOnPage
) -> Chord:
    """Convert a chord, numbering its notes `...-n1`, `-n2`, ... from the lowest up."""
    duration = Duration(note_value=chord_output.note_value, dots=chord_output.dots)
    note_outputs_from_lowest = sorted(
        chord_output.notes,
        key=lambda note_output: semitones_above_c0(pitch_from_text(note_output.pitch)),
    )
    notes = tuple(
        Note(
            element_id=element_id_from_text(f"{event_id}-n{note_number}"),
            pitch=pitch_from_text(note_output.pitch),
            duration=duration,
            tied_to_next=note_output.tied_to_next,
            provenance=event_provenance_from_output(
                event_output=note_output, measure_on_page=measure_on_page
            ),
        )
        for note_number, note_output in enumerate(
            note_outputs_from_lowest, start=FIRST_NUMBER_ON_PAGE
        )
    )
    return Chord(notes=notes)
