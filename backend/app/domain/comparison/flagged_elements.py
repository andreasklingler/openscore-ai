"""Find the elements of a score that review issues point at, for the flag score."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.domain.comparison.flags import FlagSource
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Event, Note, Rest
from app.domain.score.score import Score

type FlaggedElements = Mapping[ElementId, frozenset[FlagSource]]
"""The sources that flagged each flagged note or rest."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcedIssues:
    """The issues one part of the review raised."""

    source: FlagSource
    issues: tuple[ReviewIssue, ...]


def flagged_elements(*, score: Score, issues_by_source: Iterable[SourcedIssues]) -> FlaggedElements:
    """Name the notes and rests of `score` that each source flags.

    An issue about one note or rest flags it. An issue about a measure flags every note and
    rest of that measure in that part. Issues about a page, a part or the whole score point at
    no particular note, so they flag none.

    Args:
        score: The score the issues were found in.
        issues_by_source: The issues of each part of the review.

    Returns:
        The sources per flagged note or rest; an element nothing flags is left out.
    """
    element_ids_of_measures = _element_ids_of_measures(score)
    sources: dict[ElementId, frozenset[FlagSource]] = {}
    for sourced_issues in issues_by_source:
        for issue in sourced_issues.issues:
            for element_id in _element_ids_of_issue(
                issue=issue, element_ids_of_measures=element_ids_of_measures
            ):
                sources[element_id] = sources.get(element_id, frozenset()) | {sourced_issues.source}
    return sources


def _element_ids_of_issue(
    *, issue: ReviewIssue, element_ids_of_measures: Mapping[ElementId, tuple[ElementId, ...]]
) -> tuple[ElementId, ...]:
    if issue.target_id is None:
        return ()
    if issue.level == IssueLevel.ELEMENT:
        return (issue.target_id,)
    if issue.level == IssueLevel.MEASURE:
        return element_ids_of_measures.get(issue.target_id, ())
    return ()


def _element_ids_of_measures(score: Score) -> dict[ElementId, tuple[ElementId, ...]]:
    return {
        measure.element_id: tuple(
            element_id
            for voice in measure.voices
            for event in voice.events
            for element_id in element_ids_of_event(event)
        )
        for part in score.parts
        for measure in part.measures
    }


def element_ids_of_event(event: Event) -> tuple[ElementId, ...]:
    """The ids of a note or rest, or of the notes of a chord."""
    match event:
        case Note() | Rest():
            return (event.element_id,)
        case Chord():
            return tuple(note.element_id for note in event.notes)
