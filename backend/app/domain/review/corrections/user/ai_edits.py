"""The AI's changes a correction of the user takes along, so that they are not lost.

The AI changes nothing in a bar the user corrected, so what it changed there is saved with it.
"""

from app.domain.review.model.edits.score_edit import ScoreEdit, voice_id_of_edit
from app.domain.score.basics.element_id import VoiceId


def ai_edits_to_keep(
    *, user_edits: tuple[ScoreEdit, ...], ai_changes: tuple[tuple[ScoreEdit, ...], ...]
) -> list[ScoreEdit]:
    """The AI's changes to the bars the user's edits lock.

    A dynamic, words or slur edit is of no voice, so it keeps none.
    """
    voice_ids = {voice_id_of_edit(edit) for edit in user_edits}
    return ai_edits_in_voices(voice_ids=voice_ids, ai_changes=ai_changes)


def ai_edits_in_voices(
    *, voice_ids: set[VoiceId | None], ai_changes: tuple[tuple[ScoreEdit, ...], ...]
) -> list[ScoreEdit]:
    """Every edit of each AI change that touches one of these bars of a voice."""
    edits: list[ScoreEdit] = []
    for change in ai_changes:
        if not voice_ids.isdisjoint(map(voice_id_of_edit, change)):
            edits.extend(change)
    return edits
