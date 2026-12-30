"""A doubt put to the AI, its verdict and what becomes of it."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.review_issue import ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch


class Certainty(StrEnum):
    """How sure the AI is of a verdict."""

    SURE = "sure"
    LIKELY = "likely"
    UNSURE = "unsure"


@dataclass(frozen=True, slots=True, kw_only=True)
class AiCall:
    """Where an answer came from, recorded with the resolutions."""

    provider: str
    model: str
    prompt_version: str
    answered_at: datetime
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Doubt:
    """One thing the AI is asked about.

    Attributes:
        number: Names the doubt within its bar, from 1.
        element_id: The note, rest or measure in doubt.
        description: What looks wrong.
        issue: The review issue behind the doubt, or None for a harmony finding and for a note
            asked about because of what the user said; neither is a case.
        fixes: The fixes the AI may choose from.
        neighbour_pitches: The written pitches one step up and down, the most common misreading.
    """

    number: int
    element_id: ElementId
    description: str
    issue: ReviewIssue | None = None
    fixes: tuple[SuggestedFix, ...] = ()
    neighbour_pitches: tuple[Pitch, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class DoubtfulBar:
    """The doubts of one bar, across all parts.

    Attributes:
        measure_index: The bar.
        doubts: At least one.
    """

    measure_index: int
    doubts: tuple[Doubt, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ToldFact:
    """What the user told the AI about the bars it judges.

    Attributes:
        statement: The fact in the user's words. Left out of `repr`: it describes the sheet.
        voice_names: The voices the user selected, which the statement is about.
        repeat_offset: Set if a bar repeats the one this many bars further on (or back).
    """

    statement: str = field(repr=False)
    voice_names: tuple[str, ...]
    repeat_offset: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """The AI's answer to one doubt.

    Attributes:
        doubt: The doubt answered.
        edits: What to change; empty keeps the score as read.
        certainty: How sure the AI is.
    """

    doubt: Doubt
    edits: tuple[ScoreEdit, ...]
    certainty: Certainty


@dataclass(frozen=True, slots=True, kw_only=True)
class Resolution:
    """What the review does with one judged doubt. It is stored with the job.

    Attributes:
        element_id: The element in doubt.
        issue_id: The review issue settled; None for a harmony finding.
        edits: The AI's change; empty keeps the score as read.
        certainty: How sure the AI is.
        is_left_to_user: The issue stays an open case, with the AI's change suggested first.
        sheet_source_number: The part sheet the doubt came from, if it did. The resolution is
            forgotten when that sheet is removed or matched anew.
        is_measured: The change is the pitch measured on the page, not the AI's; the screen
            marks such a note.
    """

    element_id: ElementId
    issue_id: IssueId | None
    edits: tuple[ScoreEdit, ...]
    certainty: Certainty
    is_left_to_user: bool = False
    sheet_source_number: int | None = None
    is_measured: bool = False
