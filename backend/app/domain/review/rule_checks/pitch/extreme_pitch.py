"""Check: notes far off the staff, or outside their voice's or instrument's range, are suspicious.

Handwritten music rarely needs many ledger lines, while a misread octave or clef easily puts a
note far off the staff. In a choir part, a note outside its voice's usual range is just as
suspicious, even on the staff. The voice is the voice line's type in a shared part, else the
part's voice type, or else the one its name stands for (`Soprano`, `Alt`, `T.`). An instrument
part's notes are compared with the instrument's range by the pitch that sounds.
"""

from dataclasses import dataclass

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.review.rule_checks.basics.descriptions import describe_pitch
from app.domain.review.rule_checks.basics.settings import RuleCheckSettings
from app.domain.score.basics.signatures import Clef
from app.domain.score.instruments.instrument_ranges import (
    INSTRUMENT_RANGES,
    MAY_BE_WRITTEN_TRANSPOSED,
)
from app.domain.score.instruments.staff_position import (
    TOP_LINE_POSITION,
    ledger_lines_outside_staff,
    staff_position,
)
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.instruments.voice_type import USUAL_VOICE_RANGES, VoiceRange, VoiceType
from app.domain.score.model.events import Note, notes_of_event
from app.domain.score.model.measure import FIRST_STAFF_NUMBER
from app.domain.score.model.part_voice_types import voice_type_of_voice_line
from app.domain.score.model.score import Part
from app.domain.score.views.clef_in_force import measure_clefs
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceInMeasure

EXTREME_PITCH_CHECK_NAME = "extreme_pitch"
EXTREME_PITCH_FINDING_KEY = "range"

INSTRUMENT_LEDGER_LINE_FACTOR = 2
"""Instrument parts may use this many times the ledger lines of a voice: piano and organ music
often goes far off the staff, and only a gross misreading should be flagged."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _NoteOnStaff:
    """A note with the clef in force on its staff.

    Attributes:
        timed_note: The note, placed in time.
        note: The same note, typed as `Note`.
        clef: The clef in force on the staff the note is written on, or None before any.
        voice_number: The voice line the note belongs to.
    """

    timed_note: TimedEvent
    note: Note
    clef: Clef | None
    voice_number: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _UsualVoiceRange:
    """A part's voice type with its usual range.

    Attributes:
        voice_type: The voice type that sings the part.
        voice_range: The usual sounding range of that voice type.
    """

    voice_type: VoiceType
    voice_range: VoiceRange


def check_extreme_pitch(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find notes too far off the staff, or outside the usual range of their voice line's type.

    A note is too far off the staff when it needs more than `max_ledger_lines` ledger lines, or
    `INSTRUMENT_LEDGER_LINE_FACTOR` times that in an instrument part; this is only checked where
    a clef is in force (`check_missing_start_signatures` reports a missing clef). The voice range
    is checked for every note of a voice line with a voice type (see
    `voice_type_of_voice_line`); other notes get only the ledger-line check. A note with both
    findings gets one issue naming both; the message asks to check the clef only where one is in
    force. No fix is offered: the right pitch is unknown.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per note out of range.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        issues.extend(_issues_of_part(part_views=part_views, settings=context.settings))
    return tuple(issues)


def _issues_of_part(*, part_views: PartViews, settings: RuleCheckSettings) -> list[ReviewIssue]:
    part = part_views.part
    max_ledger_lines = _max_ledger_lines_of(part=part, settings=settings)
    issues: list[ReviewIssue] = []
    for note_on_staff in _notes_of_part(part_views):
        findings = _findings_of_note(
            note_on_staff=note_on_staff, part=part, max_ledger_lines=max_ledger_lines
        )
        if findings:
            issues.append(_out_of_range_issue(note_on_staff=note_on_staff, findings=findings))
    return issues


def _findings_of_note(
    *, note_on_staff: _NoteOnStaff, part: Part, max_ledger_lines: int
) -> tuple[str, ...]:
    """A note is suspicious if it is far off the staff, or out of its singer's or player's range."""
    usual_voice_range = _usual_voice_range_of(part=part, voice_number=note_on_staff.voice_number)
    return (
        *_ledger_line_findings(note_on_staff=note_on_staff, max_ledger_lines=max_ledger_lines),
        *_voice_range_findings(note=note_on_staff.note, usual_voice_range=usual_voice_range),
        *_instrument_range_findings(note=note_on_staff.note, part=part),
    )


def _max_ledger_lines_of(*, part: Part, settings: RuleCheckSettings) -> int:
    """The ledger lines a note of the part may need before it is flagged.

    A part on several staves is an instrument's even where nothing names the instrument.
    """
    is_on_several_staves = any(
        voice.staff_number > FIRST_STAFF_NUMBER
        for measure in part.measures
        for voice in measure.voices
    )
    if part.instrument is not None or is_on_several_staves:
        return settings.max_ledger_lines * INSTRUMENT_LEDGER_LINE_FACTOR
    return settings.max_ledger_lines


def _usual_voice_range_of(*, part: Part, voice_number: int) -> _UsualVoiceRange | None:
    voice_type = voice_type_of_voice_line(part=part, voice_number=voice_number)
    if voice_type is None:
        return None
    voice_range = USUAL_VOICE_RANGES[voice_type]
    return _UsualVoiceRange(voice_type=voice_type, voice_range=voice_range)


def _notes_of_part(part_views: PartViews) -> list[_NoteOnStaff]:
    notes_on_staff: list[_NoteOnStaff] = []
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            notes_on_staff.extend(
                _notes_of_voice(
                    part_views=part_views,
                    voice_in_measure=voice_in_measure,
                    voice_number=voice_line.voice_number,
                )
            )
    return notes_on_staff


def _notes_of_voice(
    *, part_views: PartViews, voice_in_measure: TimedVoiceInMeasure, voice_number: int
) -> list[_NoteOnStaff]:
    """The notes of one voice in one bar, each with the clef in force where it stands."""
    staff_number = voice_in_measure.staff_number
    signatures = part_views.signatures_per_measure[voice_in_measure.measure_index]
    clefs = measure_clefs(
        measure=part_views.part.measures[voice_in_measure.measure_index],
        staff_number=staff_number,
        starting_clef=signatures.clef_on_staff(staff_number),
    )
    notes_on_staff: list[_NoteOnStaff] = []
    for timed_event in voice_in_measure.events:
        clef = clefs.clef_at(timed_event.position.offset)
        for note in notes_of_event(timed_event.event):
            notes_on_staff.append(
                _NoteOnStaff(
                    timed_note=timed_event, note=note, clef=clef, voice_number=voice_number
                )
            )
    return notes_on_staff


def _ledger_line_findings(*, note_on_staff: _NoteOnStaff, max_ledger_lines: int) -> tuple[str, ...]:
    """Describe the ledger lines a note needs, e.g. `needs 6 ledger lines above the staff`.

    Returns:
        One finding when the note needs more than `max_ledger_lines`; none otherwise or when no
        clef is in force.
    """
    if note_on_staff.clef is None:
        return ()
    position = staff_position(pitch=note_on_staff.note.pitch, clef=note_on_staff.clef)
    ledger_lines = ledger_lines_outside_staff(position)
    if ledger_lines > max_ledger_lines:
        direction = "above" if position > TOP_LINE_POSITION else "below"
        return (f"needs {ledger_lines} ledger lines {direction} the staff",)
    return ()


def _voice_range_findings(
    *, note: Note, usual_voice_range: _UsualVoiceRange | None
) -> tuple[str, ...]:
    """Describe where a note leaves its voice's range, e.g. `is below the usual soprano range`.

    Returns:
        One finding when the note lies outside the range; none otherwise or without a voice type.
    """
    if usual_voice_range is None:
        return ()
    voice_range = usual_voice_range.voice_range
    if voice_range.is_below(note.pitch):
        direction = "below"
    elif voice_range.is_above(note.pitch):
        direction = "above"
    else:
        return ()
    range_text = f"{describe_pitch(voice_range.lowest)} to {describe_pitch(voice_range.highest)}"
    return (f"is {direction} the usual {usual_voice_range.voice_type} range ({range_text})",)


def _instrument_range_findings(*, note: Note, part: Part) -> tuple[str, ...]:
    """Describe where a note leaves what its part's instrument can play.

    Returns:
        One finding when the sounding pitch lies outside the range; none otherwise, or for a
        part without an instrument that has one, or whose transposition may be unknown.
    """
    instrument = part.instrument
    if instrument is None or _may_sound_otherwise(part):
        return ()
    instrument_range = INSTRUMENT_RANGES.get(instrument)
    if instrument_range is None:
        return ()
    sounding = concert_pitch(note.pitch, transposition=part.transposition)
    if instrument_range.is_below(sounding):
        direction = "below"
    elif instrument_range.is_above(sounding):
        direction = "above"
    else:
        return ()
    name = instrument.value.replace("_", " ")
    range_text = (
        f"{describe_pitch(instrument_range.lowest)} to {describe_pitch(instrument_range.highest)}"
    )
    finding = f"is {direction} what a {name} can play ({range_text})"
    if part.transposition is not None:
        finding = f"sounds as {describe_pitch(sounding)}, which {finding}"
    return (finding,)


def _may_sound_otherwise(part: Part) -> bool:
    """Whether the part may be written transposed, and nothing says by how much."""
    return part.transposition is None and part.instrument in MAY_BE_WRITTEN_TRANSPOSED


def _out_of_range_issue(*, note_on_staff: _NoteOnStaff, findings: tuple[str, ...]) -> ReviewIssue:
    note = note_on_staff.note
    issue_id = issue_id_for_element(
        check_name=EXTREME_PITCH_CHECK_NAME,
        target_id=note.element_id,
        finding_key=EXTREME_PITCH_FINDING_KEY,
    )
    joined_findings = " and ".join(findings)
    request = (
        "Please check its pitch."
        if note_on_staff.clef is None
        else "Please check its pitch and the clef."
    )
    message = f"This {describe_pitch(note.pitch)} {joined_findings}. {request}"
    return ReviewIssue(
        issue_id=issue_id,
        check_name=EXTREME_PITCH_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        position=note_on_staff.timed_note.position,
        message=message,
    )
