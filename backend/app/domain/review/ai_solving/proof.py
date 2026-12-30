"""Whether a change the AI wants to make after a harmony finding is proven.

No check saw anything wrong with such a note on the page: only the harmony of the parts did.
The AI alone is not enough to change it. It must be sure, the new pitch must be close to the
read one, and another part must sound it at the same moment, in any octave, with a note as it
was read.
"""

from functools import cached_property
from itertools import chain

from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.harmony.note_lines import SoundingNote, sounding_notes
from app.domain.review.harmony.pitches import pitch_class
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.review.rule_checks.basics.descriptions import describe_reading
from app.domain.score.basics.element_id import ElementId, VoiceId, voice_id_of_element
from app.domain.score.basics.pitch import Pitch, semitones_above_c0
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.score_position import MEASURE_START, ScorePosition
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score

AI_SUGGESTION_CHECK_NAME = "ai_suggestion"

LARGEST_MISREADING_IN_SEMITONES = 4
"""A third. A note is usually misread by a step; another part cannot prove a jump further."""


class HarmonyProof:
    """Judges harmony changes against what was read.

    A note the user has put in or confirmed since is no second source: otherwise a correction
    elsewhere could turn a change the user kept out into one the app makes.
    """

    def __init__(
        self,
        *,
        score: Score,
        edited_element_ids: frozenset[ElementId],
        locked_voice_ids: frozenset[VoiceId],
    ) -> None:
        """Keep the score the second source is looked up in, and what the user touched."""
        self._score = score
        self._edited_element_ids = edited_element_ids
        self._locked_voice_ids = locked_voice_ids

    def is_proven(self, resolution: Resolution) -> bool:
        """A harmony change needs a sure AI and another part that sounds a pitch close by.

        Every other resolution answers a review issue, which is why it was asked about.
        """
        is_about_review_issue = resolution.issue_id is not None
        if is_about_review_issue:
            return True
        is_sure = resolution.certainty is Certainty.SURE
        return is_sure and all(self.is_heard_elsewhere(edit) for edit in resolution.edits)

    def is_heard_elsewhere(self, edit: ScoreEdit) -> bool:
        """Whether the new pitch is close and another part sounds it as the note starts."""
        if not isinstance(edit, ReplaceEvent) or not isinstance(edit.replacement, NoteReading):
            return False
        note = self._sounding_note(edit.element_id)
        if note is None:
            return False
        new_pitch = self._concert_pitch_of(note=note, written_pitch=edit.replacement.pitch)
        distance = abs(semitones_above_c0(new_pitch) - semitones_above_c0(note.pitch))
        # No distance means only the spelling changes, which no other part can speak for.
        is_plausible_misreading = 0 < distance <= LARGEST_MISREADING_IN_SEMITONES
        if not is_plausible_misreading:
            return False
        return self._sounds_in_another_part(note=note, pitch=new_pitch)

    def is_pitch_heard_elsewhere(self, *, element_id: ElementId, pitch: Pitch) -> bool:
        """Whether another part sounds this written pitch of a note as the note starts."""
        note = self._sounding_note(element_id)
        if note is None:
            return False
        sounding_pitch = self._concert_pitch_of(note=note, written_pitch=pitch)
        return self._sounds_in_another_part(note=note, pitch=sounding_pitch)

    def _sounds_in_another_part(self, *, note: SoundingNote, pitch: Pitch) -> bool:
        return any(
            _sounds_at_start(other=other, note=note, pitch=pitch)
            for other in self._sounding_notes
            if self._is_as_read(other.element_id)
        )

    def _concert_pitch_of(self, *, note: SoundingNote, written_pitch: Pitch) -> Pitch:
        part = self._part_with_id(note.line.part_id)
        return concert_pitch(written_pitch, transposition=part.transposition)

    def _is_as_read(self, element_id: ElementId) -> bool:
        is_edited = element_id in self._edited_element_ids
        is_locked = voice_id_of_element(element_id) in self._locked_voice_ids
        return not (is_edited or is_locked)

    def _sounding_note(self, element_id: ElementId) -> SoundingNote | None:
        return next((note for note in self._sounding_notes if note.element_id == element_id), None)

    @cached_property
    def _sounding_notes(self) -> tuple[SoundingNote, ...]:
        return sounding_notes(self._score)

    def _part_with_id(self, part_id: ElementId) -> Part:
        return next(part for part in self._score.parts if part.element_id == part_id)


def _sounds_at_start(*, other: SoundingNote, note: SoundingNote, pitch: Pitch) -> bool:
    """Whether the other note, of another part, sounds that pitch as the note starts."""
    is_other_part = other.line.part_id != note.line.part_id
    is_sounding_at_start = (
        other.measure_index == note.measure_index and other.start <= note.start < other.end
    )
    is_same_pitch = pitch_class(other.pitch) == pitch_class(pitch)
    return is_other_part and is_sounding_at_start and is_same_pitch


def suggestion_issue(*, score: Score, resolution: Resolution) -> ReviewIssue:
    """The case for an unproven change: the user decides whether to take it.

    Args:
        score: The score the change would be made on.
        resolution: The unproven change.
    """
    measure = _measure_of_element(score=score, element_id=resolution.element_id)
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=AI_SUGGESTION_CHECK_NAME,
            target_id=resolution.element_id,
            finding_key="harmony",
        ),
        check_name=AI_SUGGESTION_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=resolution.element_id,
        page_number=measure.provenance.page_number,
        position=ScorePosition(measure_index=measure.index, offset=MEASURE_START),
        message=_suggestion_message(resolution),
        suggested_action=SuggestedFix(
            description=_describe_change(resolution.edits[0]), edits=resolution.edits
        ),
    )


def _suggestion_message(resolution: Resolution) -> str:
    if resolution.sheet_source_number is not None:
        return (
            "A part sheet has this differently, but the note heads on the page do not confirm "
            "it, so the app does not make this change by itself."
        )
    return (
        "This note does not fit the other parts. The AI suggests another pitch, but the "
        "app does not make this change by itself."
    )


def _measure_of_element(*, score: Score, element_id: ElementId) -> Measure:
    """The bar a note or rest of the score is in."""
    measures = chain.from_iterable(part.measures for part in score.parts)
    return next(measure for measure in measures if element_id in _element_ids(measure))


def _element_ids(measure: Measure) -> set[ElementId]:
    return {element.element_id for element in notes_and_rests_of_measure(measure)}


def _describe_change(edit: ScoreEdit) -> str:
    """A harmony change replaces the reading of a note."""
    if isinstance(edit, ReplaceEvent) and isinstance(edit.replacement, NoteReading):
        return f"Change to {describe_reading(edit.replacement)}"
    return "Take the AI's suggestion"
