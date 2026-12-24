"""Turn the validated AI output with voices and chords (schema 4) into a `MultiStaffPage`.

The page holds staves and the voice numbers as
read, with ids that name the staff; `app.domain.assembly.voice_assembly` builds the parts from
them. Pure, without I/O. See conversion and assembly in docs/spec/modules/transcription.md.
"""

from typing import assert_never

from app.domain.score.basics.duration import (
    Duration,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    semitones_above_c0,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
    Voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    MultiStaffPage,
    PageMeasure,
    PageMetadata,
)
from app.llm.calls.output_model import (
    printed_text_or_none,
)
from app.llm.transcription.conversion.measure_column_layout import (
    ReadPage,
    page_systems_from_read_page,
    read_staff_from_output,
)
from app.llm.transcription.conversion.page_conversion import (
    FIRST_NUMBER_ON_PAGE,
    MeasureContents,
    MeasureOnPage,
    UnconvertibleAiOutputError,
    event_from_output,
    event_provenance_from_output,
    page_measure_with_voices,
    pitch_from_text,
)
from app.llm.transcription.schemas.output_schema import (
    NoteOutput,
    RestOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    PageMetadataOutput,
    staff_outputs_by_system,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoiceOutput,
)


def _measure_from_output(
    *, measure_output: VoicedMeasureOutput, measure_on_page: MeasureOnPage
) -> PageMeasure:
    """Convert a measure and its voices; a measure without voices gets an empty one."""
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
    id_prefix = f"{measure_on_page.element_id}-v{voice_output.voice_number}"
    events = tuple(
        _event_from_voiced_output(
            event_output=event_output,
            event_id=element_id_from_text(f"{id_prefix}-e{event_number}"),
            measure_on_page=measure_on_page,
        )
        for event_number, event_output in enumerate(voice_output.events, start=FIRST_NUMBER_ON_PAGE)
    )
    return Voice(
        voice_number=voice_output.voice_number, staff_number=FIRST_STAFF_NUMBER, events=events
    )


def require_voiced_output_converts(output: VoicedPageOutput) -> None:
    """Check that the output converts into a `MultiStaffPage`, without keeping the page.

    The page schema mirrors the score model's rules, so this should always pass. It is checked
    anyway before an AI answer is used or stored: an answer the model rejects must count as
    invalid output (retried, never stored), or one bad answer would block its page for good.

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        multi_staff_page_from_voiced_output(output=output, page_number=FIRST_PAGE_NUMBER)
    except InvalidDomainValueError as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def multi_staff_page_from_voiced_output(
    *, output: VoicedPageOutput, page_number: int
) -> MultiStaffPage:
    """Convert a validated page output into its systems, staves and measures.

    Every staff stands for itself: the ids of staff k start with `Pk`. Assembly gives measures
    and events the ids of the parts and voice lines the sheet's part assignment names.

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
        metadata=_page_metadata_from_output(output=output),
        systems=page_systems_from_read_page(
            read_page=read_page, convert_measure=_measure_from_output
        ),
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


def _page_metadata_from_output(*, output: PageMetadataOutput) -> PageMetadata:
    """Take the title, composer and date printed on the page."""
    return PageMetadata(
        title=printed_text_or_none(output.title),
        composer=printed_text_or_none(output.composer),
        date_text=printed_text_or_none(output.date_text),
    )
