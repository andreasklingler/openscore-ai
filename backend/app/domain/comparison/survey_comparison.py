"""Compare what the sheet survey found with what the answer key says is on the sheet.

The survey's title, composer and list of performers are compared (assumption A15 in
docs/spec/roadmap/assumptions.md). A performer is an instrument, a voice, or unknown; voice types
are not compared.
Pure domain code without I/O.
"""

import unicodedata
from dataclasses import dataclass

from app.domain.comparison.sequence_alignment import (
    SequencePair,
    align_sequences,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.sheet.sheet_survey import (
    PerformerKind,
    SheetSurvey,
    SurveyPerformer,
    SurveyStaff,
)

type Performer = Instrument | PerformerKind
"""The instrument a performer plays; else whether it is a voice or unknown."""

INSTRUMENTS_ON_SEVERAL_STAVES = frozenset(
    {Instrument.PIANO, Instrument.ORGAN, Instrument.HARPSICHORD, Instrument.HARP}
)
"""Instruments whose braced staves one player reads; two braced violins stay two."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyExpectation:
    """What the survey should find on a sheet.

    Attributes:
        title: The title; `None` when the answer key has none.
        composer: The composer; `None` when the answer key has none.
        performers: The performers from the top of the score down.
    """

    title: str | None
    composer: str | None
    performers: tuple[Performer, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyCounts:
    """How well one survey fits its answer key.

    Attributes:
        is_title_right: `None` when the answer key has no title.
        is_composer_right: `None` when the answer key has no composer.
        performer_count: Performers in the answer key.
        found_performer_count: Those the survey found, in their order.
        extra_performer_count: Surveyed performers that match none.
    """

    is_title_right: bool | None
    is_composer_right: bool | None
    performer_count: int
    found_performer_count: int
    extra_performer_count: int


def compare_survey(*, survey: SheetSurvey, expectation: SurveyExpectation) -> SurveyCounts:
    """Compare a survey with what the answer key says.

    Texts are equal when their letters and digits are, ignoring case. Performers are aligned
    with an edit distance, so one missed staff does not make all later ones wrong.
    """
    surveyed_performers = _performers_of_staves(survey.staves)
    alignment = align_sequences(
        SequencePair(transcribed=surveyed_performers, answer_key=expectation.performers)
    )
    found_count = sum(1 for pair in alignment.aligned_pairs if pair.transcribed == pair.answer_key)
    return SurveyCounts(
        is_title_right=_is_text_right(found=survey.metadata.title, expected=expectation.title),
        is_composer_right=_is_text_right(
            found=survey.metadata.composer, expected=expectation.composer
        ),
        performer_count=len(expectation.performers),
        found_performer_count=found_count,
        extra_performer_count=len(surveyed_performers) - found_count,
    )


def _performers_of_staves(staves: tuple[SurveyStaff, ...]) -> tuple[Performer, ...]:
    """The performers from the top; the staves one player reads count once."""
    performers: list[Performer] = []
    staff_above: SurveyStaff | None = None
    for staff in staves:
        if not _continues_instrument(staff=staff, staff_above=staff_above):
            performers.extend(_compared_performer(performer) for performer in staff.performers)
        staff_above = staff
    return tuple(performers)


def _compared_performer(performer: SurveyPerformer) -> Performer:
    if performer.instrument is None:
        return performer.performer_kind
    return performer.instrument


def _continues_instrument(*, staff: SurveyStaff, staff_above: SurveyStaff | None) -> bool:
    """Whether the staff is a further staff of the instrument braced above it."""
    if staff_above is None or staff.brace_group is None:
        return False
    instrument = staff.performers[0].instrument
    return (
        staff.brace_group == staff_above.brace_group
        and instrument in INSTRUMENTS_ON_SEVERAL_STAVES
        and instrument == staff_above.performers[0].instrument
    )


def _is_text_right(*, found: str | None, expected: str | None) -> bool | None:
    if expected is None:
        return None
    if found is None:
        return False
    return _comparable_text(found) == _comparable_text(expected)


def _comparable_text(text: str) -> str:
    composed_text = unicodedata.normalize("NFC", text.casefold())
    return "".join(character for character in composed_text if character.isalnum())
