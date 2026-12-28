"""What is said to be on a sheet, and how that names and splits its parts.

The sheet survey guesses it and the user can confirm it (the reading choice). Both become a
`SheetDescription`, so parts and metadata get them in one way. Its staves are those of the first
system; they are used for the parts only when the sheet's first system has as many. See
"Applied to the score" and "Reading choice" in docs/spec/modules/survey.md. Pure domain code
without I/O.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

from app.domain.parts.assignment.first_system import (
    PERFORMERS_ON_A_SHARED_STAFF,
    first_system_positions,
    performers_by_part,
)
from app.domain.parts.assignment.part_naming import numbered_where_names_repeat
from app.domain.parts.model.part_assignment import PartAssignment, SurveyNotice
from app.domain.parts.model.part_identity import PartIdentity
from app.domain.score.basics.instrument import GRAND_STAFF_INSTRUMENTS, Instrument
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
    instrument_key_of_performer,
)
from app.domain.score.instruments.instrument_transposition import transposition_of_instrument
from app.domain.score.instruments.voice_type import VoiceLineType
from app.domain.score.model.score import Score
from app.domain.sheet.pages import PageMetadata
from app.domain.sheet.reading_choice import PerformerChoice, ReadingChoice, ReadingStaffChoice
from app.domain.sheet.sheet_survey import SheetSurvey, SurveyPerformer, SurveyStaff
from app.domain.sheet.staff_layout_choice import StaffChoice, StaffLayoutChoice, StaffSharing

# One player plays everything on their staff, also where the survey lists the instrument twice.
SINGLE_PLAYER_INSTRUMENTS = frozenset(
    {
        Instrument.PIANO,
        Instrument.HARPSICHORD,
        Instrument.ORGAN,
        Instrument.HARMONIUM,
        Instrument.CELESTA,
        Instrument.ACCORDION,
        Instrument.HARP,
        Instrument.GUITAR,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetDescription:
    """The staves and metadata of a sheet, as guessed by the survey or confirmed by the user.

    Attributes:
        layout_choice: Which staves to skip, split into two parts or keep as one part.
        performers_by_staff_number: Every staff of the first system with who sings or plays it,
            upper voice first; None for a performer that nothing names.
        metadata: Title, composer and date.
        is_confirmed: Whether the user confirmed it. A confirmed description is taken as it
            is; a guess only fills in what it knows.
    """

    layout_choice: StaffLayoutChoice
    performers_by_staff_number: Mapping[int, tuple[PerformerChoice | None, ...]]
    metadata: PageMetadata
    is_confirmed: bool


def description_from_survey(*, survey: SheetSurvey) -> SheetDescription:
    """Split every staff the survey names two singers for into two parts.

    Two players of one instrument, such as two horns, stay one part. A piano or another single
    player's instrument listed twice does not split its staff either: a chosen split would
    also keep the staff out of its keyboard part. Other staves are left to the reading. Staff
    numbers the sheet's first system lacks are ignored by part assignment.
    """
    joined_staff_numbers = staff_numbers_joined_to_staff_above(survey=survey)
    group_numbers = _group_numbers(
        staff_numbers=[staff.staff_number for staff in survey.staves],
        joined_staff_numbers=joined_staff_numbers,
    )
    layout_choice = StaffLayoutChoice(
        staves=tuple(
            StaffChoice(
                staff_number=staff.staff_number,
                sharing=_surveyed_sharing(staff),
                keyboard_group=group_numbers.get(staff.staff_number),
            )
            for staff in survey.staves
            if _is_shared_by_two(staff) or staff.staff_number in group_numbers
        )
    )
    return SheetDescription(
        layout_choice=layout_choice,
        performers_by_staff_number={
            staff.staff_number: tuple(
                _surveyed_performer(performer=performer, printed_label=staff.printed_label)
                for performer in staff.performers
            )
            for staff in survey.staves
        },
        metadata=survey.metadata,
        is_confirmed=False,
    )


def staff_numbers_joined_to_staff_above(*, survey: SheetSurvey) -> frozenset[int]:
    """The staves the survey shows to be one instrument with the staff above them.

    Both are in one brace group, and what their performers and printed labels name is one
    instrument a single player reads on several staves, such as a piano or an organ with its
    pedal staff. A staff that nothing names goes with the other one.
    """
    return frozenset(
        below.staff_number
        for above, below in pairwise(survey.staves)
        if below.brace_group is not None
        and above.brace_group == below.brace_group
        and _is_one_grand_staff_instrument(above=above, below=below)
    )


def description_from_reading_choice(*, choice: ReadingChoice) -> SheetDescription:
    """Take the staves and metadata exactly as the user confirmed them."""
    group_numbers = _group_numbers(
        staff_numbers=[staff.staff_number for staff in choice.staves],
        joined_staff_numbers=frozenset(
            staff.staff_number for staff in choice.staves if staff.is_joined_to_staff_above
        ),
    )
    layout_choice = StaffLayoutChoice(
        staves=tuple(
            StaffChoice(
                staff_number=staff.staff_number,
                sharing=_sharing_of(staff),
                is_skipped=staff.is_skipped,
                keyboard_group=group_numbers.get(staff.staff_number),
                is_kept_apart=_is_kept_apart(staff=staff, group_numbers=group_numbers),
            )
            for staff in choice.staves
        )
    )
    return SheetDescription(
        layout_choice=layout_choice,
        performers_by_staff_number={
            staff.staff_number: staff.performers for staff in choice.staves
        },
        metadata=choice.metadata,
        is_confirmed=True,
    )


def description_fits_assignment(
    *, description: SheetDescription, part_assignment: PartAssignment
) -> bool:
    """Whether the description names as many staves as the first system of the sheet has."""
    staff_count = len(description.performers_by_staff_number)
    return staff_count == len(first_system_positions(part_assignment))


def part_assignment_with_description(
    *, part_assignment: PartAssignment, description: SheetDescription
) -> PartAssignment:
    """Name the parts, and give them voices and instruments, as the description says.

    A part takes them from the staff of the first system it is read from. A part that is not on
    the first system, or that nothing names, stays as it is. When the description does not fit
    the sheet, all parts stay as they are and the assignment says so. Repeated names are
    numbered in a guess only; what the user typed is kept.
    """
    if not description_fits_assignment(description=description, part_assignment=part_assignment):
        return replace(part_assignment, survey_notice=_mismatch_notice(description))
    described_performers = performers_by_part(
        part_assignment=part_assignment,
        performers_by_staff_number=description.performers_by_staff_number,
    )
    parts = tuple(
        _described_part(
            part=part,
            performers=described_performers.get(part.element_id, ()),
            is_confirmed=description.is_confirmed,
        )
        for part in part_assignment.parts
    )
    if not description.is_confirmed:
        parts = numbered_where_names_repeat(parts)
    return replace(part_assignment, parts=parts)


def score_with_description_metadata(*, score: Score, description: SheetDescription) -> Score:
    """Take title, composer and date from the description.

    Confirmed ones replace the score's, empty ones included; guessed ones only where the survey
    read them.
    """
    metadata = description.metadata
    if description.is_confirmed:
        return replace(
            score,
            title=metadata.title,
            composer=metadata.composer,
            date_text=metadata.date_text,
        )
    return replace(
        score,
        title=metadata.title or score.title,
        composer=metadata.composer or score.composer,
        date_text=metadata.date_text or score.date_text,
    )


def _is_kept_apart(*, staff: ReadingStaffChoice, group_numbers: Mapping[int, int]) -> bool:
    """The user separated the staff from the one above, and none below is joined to it."""
    is_separated_from_above = staff.is_joined_to_staff_above is False
    is_in_a_group = staff.staff_number in group_numbers
    return is_separated_from_above and not is_in_a_group


def _group_numbers(
    *, staff_numbers: Sequence[int], joined_staff_numbers: frozenset[int]
) -> dict[int, int]:
    """Number each run of joined staves; a staff joined to none has no number."""
    group_numbers: dict[int, int] = {}
    for above, below in pairwise(staff_numbers):
        if below in joined_staff_numbers:
            group_number = group_numbers.setdefault(above, len(set(group_numbers.values())) + 1)
            group_numbers[below] = group_number
    return group_numbers


def _is_one_grand_staff_instrument(*, above: SurveyStaff, below: SurveyStaff) -> bool:
    """Nobody sings on the two staves, and all they name is one instrument with several staves."""
    can_each_be_one_player = _is_one_player_or_alone(above) and _is_one_player_or_alone(below)
    performers = (*above.performers, *below.performers)
    is_sung = any(performer.voice_type is not None for performer in performers)
    named = _named_instruments((above, below))
    is_one_grand_staff_instrument = len(named) == 1 and named <= GRAND_STAFF_INSTRUMENTS
    return can_each_be_one_player and not is_sung and is_one_grand_staff_instrument


def _named_instruments(staves: Sequence[SurveyStaff]) -> set[Instrument]:
    """The instruments that performers and printed labels name; "other" says nothing."""
    named: set[Instrument | None] = set()
    for staff in staves:
        named.update(performer.instrument for performer in staff.performers)
        if staff.printed_label is not None:
            named.add(instrument_from_label(staff.printed_label))
    return {
        instrument
        for instrument in named
        if instrument is not None and instrument is not Instrument.OTHER
    }


def _is_one_player_or_alone(staff: SurveyStaff) -> bool:
    """Whether the staff holds one performer, or one player's instrument listed twice."""
    return len(staff.performers) == 1 or _is_one_player(
        [performer.instrument for performer in staff.performers]
    )


def _surveyed_sharing(staff: SurveyStaff) -> StaffSharing | None:
    """How the survey's performers share the staff, None where they make no shared staff."""
    if not _is_shared_by_two(staff):
        return None
    instruments = [performer.instrument for performer in staff.performers]
    return StaffSharing.JOINT if _is_one_instrument(instruments) else StaffSharing.SPLIT


def _is_one_instrument(instruments: Sequence[Instrument | None]) -> bool:
    """Whether all the performers play the same instrument, one that is in the list."""
    return len(set(instruments)) == 1 and instruments[0] not in (None, Instrument.OTHER)


def _is_shared_by_two(staff: SurveyStaff) -> bool:
    """Whether two performers share the staff, other than one player listed twice."""
    if len(staff.performers) != PERFORMERS_ON_A_SHARED_STAFF:
        return False
    instruments = [performer.instrument for performer in staff.performers]
    return not _is_one_player(instruments)


def _is_one_player(instruments: Sequence[Instrument | None]) -> bool:
    """Whether all the performers are the same single player's instrument."""
    distinct = set(instruments)
    return len(distinct) == 1 and distinct <= SINGLE_PLAYER_INSTRUMENTS


def _sharing_of(staff: ReadingStaffChoice) -> StaffSharing:
    """One performer is one part; two are split unless the user joined them."""
    if len(staff.performers) < PERFORMERS_ON_A_SHARED_STAFF:
        return StaffSharing.JOINT
    return staff.sharing or StaffSharing.SPLIT


def _surveyed_performer(
    *, performer: SurveyPerformer, printed_label: str | None
) -> PerformerChoice | None:
    """`Soprano` or `Piano`; None when the survey does not say who it is."""
    if performer.voice_type is not None:
        name = performer.voice_type.value.capitalize()
    elif performer.instrument is not None and performer.instrument is not Instrument.OTHER:
        name = performer.instrument.value.replace("_", " ").capitalize()
    else:
        return None
    return PerformerChoice(
        name=name,
        voice_type=performer.voice_type,
        instrument=performer.instrument,
        instrument_key=instrument_key_of_performer(
            performer.instrument, printed_label=printed_label
        ),
    )


def _described_part(
    *, part: PartIdentity, performers: Sequence[PerformerChoice | None], is_confirmed: bool
) -> PartIdentity:
    """Name the part after its performers; one performer also gives voice or instrument."""
    named = [performer for performer in performers if performer is not None]
    if not named or len(named) != len(performers):
        return part
    # A guess lists two horns as two performers of one name; the part is named once.
    if not is_confirmed and _is_one_instrument([performer.instrument for performer in named]):
        named = named[:1]
    name = "/".join(performer.name for performer in named)
    if len(named) > 1:
        return _joint_part(part=part, name=name, performers=named)
    (performer,) = named
    transposition = transposition_of_instrument(performer.instrument, key=performer.instrument_key)
    # A guess without a key leaves the one the reading found on the staff's label.
    if transposition is None and not is_confirmed and performer.instrument is part.instrument:
        transposition = part.transposition
    return replace(
        part,
        name=name,
        voice_type=performer.voice_type,
        instrument=performer.instrument,
        transposition=transposition,
        voice_line_types=(),
    )


def _joint_part(
    *, part: PartIdentity, name: str, performers: Sequence[PerformerChoice]
) -> PartIdentity:
    """Make a part that two performers share.

    Two of one instrument in one key, such as two horns in F, keep both; otherwise the part
    has neither and sounds as written.
    """
    shared = {(performer.instrument, performer.instrument_key) for performer in performers}
    instrument, key = next(iter(shared)) if len(shared) == 1 else (None, None)
    return replace(
        part,
        name=name,
        voice_type=None,
        instrument=instrument,
        transposition=transposition_of_instrument(instrument, key=key),
        voice_line_types=_voice_line_types(performers),
    )


def _voice_line_types(performers: Sequence[PerformerChoice]) -> tuple[VoiceLineType, ...]:
    """Who sings which voice line of a joint part; empty unless both are choir voices."""
    voice_types = [performer.voice_type for performer in performers if performer.voice_type]
    if len(voice_types) != len(performers):
        return ()
    return tuple(
        VoiceLineType(voice_number=voice_number, voice_type=voice_type)
        for voice_number, voice_type in enumerate(voice_types, start=1)
    )


def _mismatch_notice(description: SheetDescription) -> SurveyNotice:
    if description.is_confirmed:
        return SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS
    return SurveyNotice.STAFF_COUNT_DIFFERS
