"""A two-part score with issues and verdicts, for tests of AI solving."""

from dataclasses import replace

from app.domain.review.ai_solving.resolutions import (
    Certainty,
    Doubt,
    Verdict,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.model.score import (
    Score,
)
from tests.support.sample_part_scores import QUARTER, PartNotes, score_of_parts

SOPRANO_NOTE = element_id_from_text("P1-pg1-m1-v1-e1")
ALTO_NOTE = element_id_from_text("P2-pg1-m1-v1-e1")


def two_part_score() -> Score:
    return score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CDEF", "GGGG")),
        PartNotes(part_id="P2", name="Alto", measures=("EFGA", "CCCC")),
    )


def change_to_d(element_id: str = SOPRANO_NOTE) -> ReplaceEvent:
    pitch = Pitch(step=Step.D, alteration=0, octave=4)
    reading = NoteReading(pitch=pitch, duration=QUARTER)
    return ReplaceEvent(element_id=element_id_from_text(element_id), replacement=reading)


def change_to_e() -> ReplaceEvent:
    """Make the soprano's first note an E."""
    pitch = Pitch(step=Step.E, alteration=0, octave=4)
    reading = NoteReading(pitch=pitch, duration=QUARTER)
    return ReplaceEvent(element_id=SOPRANO_NOTE, replacement=reading)


def issue_about(element_id: str, *, fixes: tuple[SuggestedFix, ...] = ()) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name="low_confidence",
        target_id=element_id_from_text(element_id),
        finding_key="doubt",
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name="low_confidence",
        level=IssueLevel.ELEMENT,
        target_id=element_id_from_text(element_id),
        message="Hard to read.",
        suggested_action=fixes[0] if fixes else None,
        other_fixes=fixes[1:],
    )


def verdict(element_id: str, *, certainty: Certainty, edits: tuple[ScoreEdit, ...] = ()) -> Verdict:
    """The AI's answer about an element that has a review issue."""
    doubt = Doubt(
        number=1,
        element_id=element_id_from_text(element_id),
        description="Hard to read.",
        issue=issue_about(element_id),
    )
    return Verdict(doubt=doubt, edits=edits, certainty=certainty)


def harmony_verdict(
    element_id: str, *, certainty: Certainty, edits: tuple[ScoreEdit, ...] = ()
) -> Verdict:
    """The AI's answer about an element only the harmony check doubted."""
    with_issue = verdict(element_id, certainty=certainty, edits=edits)
    return replace(with_issue, doubt=replace(with_issue.doubt, issue=None))
