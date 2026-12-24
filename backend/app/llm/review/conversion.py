"""Turn the AI's answer about a bar into verdicts with score edits."""

from app.domain.review.ai_solving.resolutions import (
    Certainty,
    Doubt,
    DoubtfulBar,
    Verdict,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.model.events import (
    Note,
    notes_and_rests_of_event,
)
from app.domain.score.model.score import (
    Score,
)
from app.llm.review.output_schema import (
    BarReviewOutput,
    DoubtVerdictOutput,
)
from app.llm.transcription.conversion.page_conversion import (
    pitch_from_text,
)


def verdicts_from_output(
    *, output: BarReviewOutput, bar: DoubtfulBar, score: Score
) -> tuple[Verdict, ...]:
    """Match each answer to its doubt.

    Answers that name no doubt, or ask for a change that can't be made, are left out, so
    their doubt counts as not judged.
    """
    doubts_by_number = {doubt.number: doubt for doubt in bar.doubts}
    verdicts: dict[int, Verdict] = {}
    for answer in output.verdicts:
        doubt = doubts_by_number.get(answer.doubt)
        if doubt is None:
            continue
        edits = _edits_of_answer(answer=answer, doubt=doubt, score=score)
        if edits is None:
            continue
        certainty = Certainty(answer.certainty)
        verdicts[doubt.number] = Verdict(doubt=doubt, edits=edits, certainty=certainty)
    return tuple(verdicts.values())


def _edits_of_answer(
    *, answer: DoubtVerdictOutput, doubt: Doubt, score: Score
) -> tuple[ScoreEdit, ...] | None:
    match answer.choice:
        case "as_read":
            return ()
        case "fix":
            fix_number = answer.fix_number
            if fix_number is None or not 1 <= fix_number <= len(doubt.fixes):
                return None
            return doubt.fixes[fix_number - 1].edits
        case "pitch":
            if answer.pitch is None:
                return None
            return _pitch_change(doubt=doubt, pitch=pitch_from_text(answer.pitch), score=score)


def _pitch_change(*, doubt: Doubt, pitch: Pitch, score: Score) -> tuple[ScoreEdit, ...] | None:
    note = _find_note(element_id=doubt.element_id, score=score)
    if note is None:
        return None
    if note.pitch == pitch:
        return ()
    reading = NoteReading(pitch=pitch, duration=note.duration, tied_to_next=note.tied_to_next)
    return (ReplaceEvent(element_id=note.element_id, replacement=reading),)


def _find_note(*, element_id: str, score: Score) -> Note | None:
    for part in score.parts:
        for measure in part.measures:
            for voice in measure.voices:
                for event in voice.events:
                    for element in notes_and_rests_of_event(event):
                        if element.element_id == element_id and isinstance(element, Note):
                            return element
    return None
