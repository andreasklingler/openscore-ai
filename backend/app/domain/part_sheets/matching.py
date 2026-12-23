"""Suggest which part of the score a part sheet is; the user confirms it.

The suggestion goes by the notes: how much of the sheet's pitch sequence is also in a part, in
order. A name that agrees (the label read on the sheet, or the file name) adds to it.
"""

from difflib import SequenceMatcher
from pathlib import PurePath

from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_of_event
from app.domain.score.part_voice_types import voice_types_of_part
from app.domain.score.pitch import Pitch
from app.domain.score.score import Part, Score
from app.domain.score.voice_type import voice_type_from_part_name

NAME_AGREEMENT_BONUS = 0.25
"""Added to the note similarity (0 to 1) when a name or instrument agrees."""
MINIMUM_SUGGESTION_SCORE = 0.3
"""Below this nothing is suggested: the sheet is probably music the score does not hold."""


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
    names = (sheet_part.name, PurePath(upload_file_name).stem.replace("_", " "))
    ratings: list[tuple[float, ElementId]] = []
    for part in score.parts:
        rating = _similarity(first=sheet_pitches, second=_pitches_of_part(part))
        if _is_named_like(part=part, sheet_part=sheet_part, names=names):
            rating += NAME_AGREEMENT_BONUS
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
    """How much of two pitch sequences is common, in order: 0 to 1."""
    matcher = SequenceMatcher(a=first, b=second, autojunk=False)
    return matcher.ratio()


def _is_named_like(*, part: Part, sheet_part: Part, names: tuple[str, ...]) -> bool:
    """Whether a name of the sheet, or its instrument, is the part's."""
    if part.instrument is not None and part.instrument is sheet_part.instrument:
        return True
    voice_types = voice_types_of_part(part)
    for name in names:
        if name.casefold() == part.name.casefold():
            return True
        voice_type = voice_type_from_part_name(name)
        if voice_type is not None and voice_types == (voice_type,):
            return True
    return False
