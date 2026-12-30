"""A change of the key signature by the user: the printed keys, and the notes that follow it."""

from dataclasses import dataclass

from app.domain.review.corrections.user.annotation_changes import (
    ImpossibleCorrectionError,
    changed_note_error,
)
from app.domain.review.handling.sign_changes import KeyRun, key_runs, score_with_sign
from app.domain.review.model.edits.bar_edit_types import SetVoice
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import SetKeySignature
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.model.key_repitch import KeyRepitch, measure_in_key
from app.domain.score.model.score import Score
from app.domain.score.views.direction_places import direction_place_of
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.spanners_at import part_with_element


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySignatureChange:
    """The key signature from the bar a note or rest stands in, as its part writes it."""

    element_id: ElementId
    expected: EventReading
    expected_key_signature: KeySignature | None
    key_signature: KeySignature


def key_change_edits(*, shown_score: Score, change: KeySignatureChange) -> tuple[ScoreEdit, ...]:
    """The bars whose notes follow the new key, then the key itself.

    The bars are the user's from then on, like any bar with a note they corrected.

    Raises:
        ScoreVersionConflictError: If the key changed in the meantime.
        ImpossibleCorrectionError: If every part has this key already.
    """
    edit = _key_edit(shown_score=shown_score, change=change)
    if score_with_sign(score=shown_score, edit=edit) == shown_score:
        message = "The bar already has this key signature."
        raise ImpossibleCorrectionError(message=message)
    # To keep the notes as they are instead, leave these out.
    voice_edits = _voice_edits_following_the_key(runs=key_runs(score=shown_score, edit=edit))
    return (*voice_edits, edit)


def _key_edit(*, shown_score: Score, change: KeySignatureChange) -> SetKeySignature:
    found = direction_place_of(score=shown_score, element_id=change.element_id)
    part = part_with_element(score=shown_score, element_id=change.element_id)
    if found is None or part is None:
        raise changed_note_error()
    shown_key = effective_signatures(part)[found.measure.index].key_signature
    if shown_key != change.expected_key_signature:
        raise changed_note_error()
    return SetKeySignature(
        element_id=change.element_id,
        measure_id=found.measure.element_id,
        key_signature=change.key_signature,
    )


def _voice_edits_following_the_key(*, runs: list[KeyRun]) -> list[SetVoice]:
    """One edit for each voice of a bar whose notes are others in the new key."""
    edits: list[SetVoice] = []
    for run in runs:
        key_repitch = KeyRepitch(
            old_fifths=run.old_fifths, new_fifths=run.new_fifths, kept_ids=frozenset()
        )
        for measure in run.measures:
            new_measure = measure_in_key(measure=measure, key_repitch=key_repitch)
            edits.extend(
                SetVoice(element_id=measure.element_id, voice=new_voice)
                for old_voice, new_voice in zip(measure.voices, new_measure.voices, strict=True)
                if new_voice != old_voice
            )
    return edits
