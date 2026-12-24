"""Suggest which part of the score a part sheet is; the user confirms it.

The suggestion goes by the notes: how much of the sheet's pitch sequence is also in a part, in
order. A name that agrees (the label read on the sheet, or the file name) adds to it.
"""

import re
from difflib import SequenceMatcher
from pathlib import PurePath

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.instruments.instrument_names import (
    instrument_from_label,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
    voice_type_from_part_name,
)
from app.domain.score.model.events import (
    notes_of_event,
)
from app.domain.score.model.part_voice_types import (
    voice_types_of_part,
)
from app.domain.score.model.score import (
    Part,
    Score,
)

NAME_AGREEMENT_BONUS = 0.25
"""Added to the note similarity (0 to 1) when a name or instrument agrees."""
EXACT_NAME_BONUS = 0.35
"""Added instead when a name of the sheet is the part's name, so `Soprano 2` beats `Soprano 1`."""
MINIMUM_SUGGESTION_SCORE = 0.3
"""Below this nothing is suggested: the sheet is probably music the score does not hold."""
_PLACEHOLDER_NAME = re.compile(r"Part \d+")
_PART_NUMBER = re.compile(r"\d+\.?|I{1,3}|IV", re.IGNORECASE)


def main_part_of_sheet(sheet_score: Score) -> Part:
    """The part of a part sheet's score to compare: the one with the most notes.

    A part sheet normally reads as one part; further ones are cues or stray staves.
    """
    return max(sheet_score.parts, key=lambda part: len(_pitches_of_part(part)))


def suggested_part_of_sheet(
    *, score: Score, sheet_score: Score, upload_file_name: str
) -> ElementId | None:
    """The part of `score` the sheet most likely is, or None when no part is clearly it.

    Args:
        score: The score read from the full sheet.
        sheet_score: The score read from the part sheet.
        upload_file_name: The sheet's file name, which often names the part.
    """
    sheet_part = main_part_of_sheet(sheet_score)
    sheet_pitches = _pitches_of_part(sheet_part)
    file_name = PurePath(upload_file_name).stem.replace("_", " ")
    names = tuple(name for name in (sheet_part.name, file_name) if not _is_placeholder(name))
    ratings: list[tuple[float, ElementId]] = []
    for part in score.parts:
        rating = _similarity(first=sheet_pitches, second=_pitches_of_part(part))
        rating += _name_bonus(part=part, sheet_part=sheet_part, names=names)
        ratings.append((rating, part.element_id))
    ratings.sort(key=lambda rated: rated[0], reverse=True)
    best_rating, best_part_id = ratings[0]
    is_tied = len(ratings) > 1 and ratings[1][0] == best_rating
    if best_rating < MINIMUM_SUGGESTION_SCORE or is_tied:
        return None
    return best_part_id


def _pitches_of_part(part: Part) -> tuple[Pitch, ...]:
    return tuple(
        note.pitch
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        for note in notes_of_event(event)
    )


def _similarity(*, first: tuple[Pitch, ...], second: tuple[Pitch, ...]) -> float:
    """How much of two pitch sequences is common, in order: 0 to 1; 0 without notes."""
    if not first or not second:
        return 0.0
    matcher = SequenceMatcher(a=first, b=second, autojunk=False)
    return matcher.ratio()


def _is_placeholder(name: str) -> bool:
    """Whether a name is the one a part gets when nothing was read, like `Part 1`."""
    return _PLACEHOLDER_NAME.fullmatch(name) is not None


def _name_bonus(*, part: Part, sheet_part: Part, names: tuple[str, ...]) -> float:
    """What the sheet's names and instrument add to the rating of a part."""
    if any(name.casefold() == part.name.casefold() for name in names):
        return EXACT_NAME_BONUS
    if _is_same_instrument(part=part, sheet_part=sheet_part, names=names):
        return NAME_AGREEMENT_BONUS
    voice_types = voice_types_of_part(part)
    if any(_voice_type_of_name(name) in voice_types for name in names):
        return NAME_AGREEMENT_BONUS
    return 0.0


def _is_same_instrument(*, part: Part, sheet_part: Part, names: tuple[str, ...]) -> bool:
    """Whether the sheet's instrument, read or named, is the part's."""
    sheet_instruments = {sheet_part.instrument, *(instrument_from_label(name) for name in names)}
    sheet_instruments -= {None, Instrument.OTHER}
    return part.instrument in sheet_instruments


def _voice_type_of_name(name: str) -> VoiceType | None:
    """The voice type of a name that is only a voice and maybe its number.

    `Alto 2` is a voice; `Alto flute` and `Bass clarinet` are instruments.
    """
    further_words = name.split()[1:]
    if not all(_PART_NUMBER.fullmatch(word) for word in further_words):
        return None
    return voice_type_from_part_name(name)
