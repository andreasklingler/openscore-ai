"""Turn the validated AI output with voices and chords (schema 4) into a `MultiStaffPage`.

Element ids name the part and voice line the part
assignment gives each voice, so a split staff's two voices have ids of two parts. The page
still holds staves and the voice numbers as read; assembly builds the parts from them. Pure,
without I/O. See conversion and assembly in docs/spec/modules/transcription.md.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.assembly import PartIdentity
from app.domain.measure_columns import MeasureColumn, measure_id_in_column
from app.domain.pages import MultiStaffPage, PageMeasure, PageMetadata
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.score.duration import Duration
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Chord, Event, Note
from app.domain.score.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.score.pitch import semitones_above_c0
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.score.signatures import FIRST_STAFF_NUMBER
from app.domain.validation import InvalidDomainValueError
from app.llm.output_model import printed_text_or_none
from app.llm.transcription.measure_column_layout import (
    ReadPage,
    ReadStaff,
    page_systems_from_read_page,
    read_staff_from_output,
)
from app.llm.transcription.output_schema import NoteOutput, RestOutput
from app.llm.transcription.page_conversion import (
    FIRST_NUMBER_ON_PAGE,
    MeasureContents,
    MeasureOnPage,
    UnconvertibleAiOutputError,
    event_from_output,
    event_provenance_from_output,
    page_measure_with_voices,
    pitch_from_text,
)
from app.llm.transcription.staff_output_schema import PageMetadataOutput, staff_outputs_by_system
from app.llm.transcription.voiced_output_schema import (
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoicedStaffOutput,
    VoiceOutput,
)

SECOND_VOICE_NUMBER = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class _AssignedStaffVoices:
    """The assigned voices of one page's staves, by staff and voice number read on it."""

    voices_by_position: Mapping[StaffPosition, Mapping[int, AssignedVoice]]
    skipped_positions: frozenset[StaffPosition]

    def measure_part_id(self, position: StaffPosition) -> ElementId:
        """The part a staff's measure ids name: the one that takes its first voice.

        A skipped staff is converted too, because staff numbers must not have gaps; its ids
        name no part and never reach a score.

        Raises:
            InvalidDomainValueError: If the staff is neither assigned nor skipped.
        """
        if position in self.skipped_positions:
            return element_id_from_text(f"skipped{position.staff_number}")
        voices = self.voices_by_position.get(position)
        if not voices:
            message = f"no part is assigned to {position}"
            raise InvalidDomainValueError(message)
        return voices[min(voices)].part_id

    def voice_id_prefix(self, *, measure_on_page: MeasureOnPage, voice_number: int) -> str:
        """The start of the event ids of a voice, e.g. `P2-pg3-m5-v1`."""
        position = StaffPosition(
            page_number=measure_on_page.page_number,
            system_number=measure_on_page.system_number,
            staff_number=measure_on_page.staff_number,
        )
        if position in self.skipped_positions:
            return f"{measure_on_page.element_id}-v{voice_number}"
        assigned_voice = self.voices_by_position[position].get(voice_number)
        if assigned_voice is None:
            message = f"voice {voice_number} of {position} is assigned to no part"
            raise InvalidDomainValueError(message)
        measure_column = MeasureColumn(
            page_number=measure_on_page.page_number,
            system_number=measure_on_page.system_number,
            column_number=measure_on_page.column_number,
        )
        measure_id = measure_id_in_column(
            part_id=assigned_voice.part_id, measure_column=measure_column
        )
        return f"{measure_id}-v{assigned_voice.voice_number_in_part}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _AssignedMeasureConverter:
    """Convert measures of an output with voices, naming the assigned parts in ids."""

    staff_voices: _AssignedStaffVoices

    def __call__(
        self, *, measure_output: VoicedMeasureOutput, measure_on_page: MeasureOnPage
    ) -> PageMeasure:
        """Convert one measure; a measure without any voice gets an empty voice 1."""
        voices = tuple(
            self._voice_from_output(voice_output=voice_output, measure_on_page=measure_on_page)
            for voice_output in sorted(measure_output.voices, key=lambda voice: voice.voice_number)
        )
        if not voices:
            voices = (
                Voice(voice_number=FIRST_VOICE_NUMBER, staff_number=FIRST_STAFF_NUMBER, events=()),
            )
        contents = MeasureContents(voices=voices, measure_on_page=measure_on_page)
        return page_measure_with_voices(measure_output=measure_output, contents=contents)

    def _voice_from_output(
        self, *, voice_output: VoiceOutput, measure_on_page: MeasureOnPage
    ) -> Voice:
        """Convert the events of one voice, giving each its id in the assigned voice line."""
        events: list[Event] = []
        for event_number, event_output in enumerate(
            voice_output.events, start=FIRST_NUMBER_ON_PAGE
        ):
            # Looked up only for events: an empty voice without a part is fine.
            prefix = self.staff_voices.voice_id_prefix(
                measure_on_page=measure_on_page, voice_number=voice_output.voice_number
            )
            event = _event_from_voiced_output(
                event_output=event_output,
                event_id=element_id_from_text(f"{prefix}-e{event_number}"),
                measure_on_page=measure_on_page,
            )
            events.append(event)
        return Voice(
            voice_number=voice_output.voice_number,
            staff_number=FIRST_STAFF_NUMBER,
            events=tuple(events),
        )


def require_voiced_output_converts(output: VoicedPageOutput) -> None:
    """Check that the output converts into a `MultiStaffPage`, without keeping the page.

    The page schema mirrors the score model's rules, so this should always pass. It is checked
    anyway before an AI answer is used or stored: an answer the model rejects must count as
    invalid output (retried, never stored), or one bad answer would block its page for good.
    The sheet's part assignment is not known yet, so each staff stands for its own part.

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        multi_staff_page_from_voiced_output(
            output=output,
            page_number=FIRST_PAGE_NUMBER,
            part_assignment=_part_per_staff_assignment(output),
        )
    except InvalidDomainValueError as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def multi_staff_page_from_voiced_output(
    *, output: VoicedPageOutput, page_number: int, part_assignment: PartAssignment
) -> MultiStaffPage:
    """Convert the AI output for one page into a `MultiStaffPage`.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.
        part_assignment: The part of every staff of the sheet, or that it is skipped.

    Returns:
        The page with its systems from top to bottom; a staff's measures hold its voices.

    Raises:
        InvalidDomainValueError: If a staff, or a voice with events, is assigned to no part.
    """
    staff_voices = _staff_voices_from_assignment(part_assignment)
    read_page = ReadPage(
        page_number=page_number,
        systems=tuple(
            tuple(
                _assigned_read_staff(
                    staff_output=staff_output,
                    page_number=page_number,
                    staff_voices=staff_voices,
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
            read_page=read_page,
            convert_measure=_AssignedMeasureConverter(staff_voices=staff_voices),
        ),
    )


def _part_per_staff_assignment(output: VoicedPageOutput) -> PartAssignment:
    """Give staff k of every system the part `Pk`, with both of its voices."""
    positions = [
        StaffPosition(
            page_number=FIRST_PAGE_NUMBER,
            system_number=staff.system_number,
            staff_number=staff.staff_number,
        )
        for staff in output.staves
    ]
    part_numbers = sorted({position.staff_number for position in positions})
    return PartAssignment(
        parts=tuple(
            PartIdentity(element_id=_staff_part_id(number), name=f"Part {number}")
            for number in part_numbers
        ),
        staff_assignments=tuple(
            StaffAssignment(
                position=position,
                voices=tuple(
                    AssignedVoice(
                        part_id=_staff_part_id(position.staff_number),
                        read_voice_number=voice_number,
                        voice_number_in_part=voice_number,
                    )
                    for voice_number in (FIRST_VOICE_NUMBER, SECOND_VOICE_NUMBER)
                ),
            )
            for position in positions
        ),
    )


def _staff_part_id(staff_number: int) -> ElementId:
    return element_id_from_text(f"P{staff_number}")


def _staff_voices_from_assignment(part_assignment: PartAssignment) -> _AssignedStaffVoices:
    return _AssignedStaffVoices(
        voices_by_position={
            assignment.position: {voice.read_voice_number: voice for voice in assignment.voices}
            for assignment in part_assignment.staff_assignments
        },
        skipped_positions=part_assignment.skipped_positions,
    )


def _assigned_read_staff(
    *, staff_output: VoicedStaffOutput, page_number: int, staff_voices: _AssignedStaffVoices
) -> ReadStaff[VoicedMeasureOutput]:
    """Take a staff as read, with the measure ids of its assigned part."""
    read_staff = read_staff_from_output(
        staff_output=staff_output, measure_outputs=staff_output.measures
    )
    position = StaffPosition(
        page_number=page_number,
        system_number=staff_output.system_number,
        staff_number=staff_output.staff_number,
    )
    return replace(read_staff, part_id=staff_voices.measure_part_id(position))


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
