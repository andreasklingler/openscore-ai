"""The changes of a job's score, newest first, made from the versions that are kept anyway."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from itertools import pairwise

from app.domain.history.bar_changes import BarChange, bar_changes
from app.domain.jobs.score_versions import (
    SavedScoreVersion,
    ScoreChangeCause,
    ScoreVersion,
    next_score_version,
)
from app.domain.review.model.recorded_decisions import RecordedDecision, is_user_correction
from app.domain.score.model.score import Score


class Author(StrEnum):
    """Who changed the score."""

    USER = "user"
    ACCEPTED_FIX = "accepted_fix"
    """A suggested fix the user accepted."""
    UNDO = "undo"
    PAGE_RETRY = "page_retry"
    AUTOMATIC = "automatic"
    """Changes the app makes while showing the score; no version holds them."""
    UNKNOWN = "unknown"
    """A change from before causes were saved, whose record is gone."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryEntry:
    """One saved change of the score."""

    version: ScoreVersion
    """The version the change made."""
    made_at: datetime
    author: Author
    changes: tuple[BarChange, ...]


def history_entries(
    *, versions: tuple[SavedScoreVersion, ...], decisions: tuple[RecordedDecision, ...]
) -> tuple[HistoryEntry, ...]:
    """One entry for every version that changed notes, rests or words, newest first.

    Args:
        versions: Consecutive versions of one job, oldest first; the oldest one only serves
            to compare the next with.
        decisions: The job's decisions.
    """
    authors = _authors_by_decision(decisions)
    entries: list[HistoryEntry] = []
    for before, after in pairwise(versions):
        changes = bar_changes(before=before.score, after=after.score)
        if changes:
            author = _author(version=after, authors_by_decision=authors)
            entry = HistoryEntry(
                version=after.version, made_at=after.created_at, author=author, changes=changes
            )
            entries.append(entry)
    return tuple(reversed(entries))


def _authors_by_decision(
    decisions: tuple[RecordedDecision, ...],
) -> dict[ScoreVersion, Author]:
    """Who made each version that a record still tells of."""
    authors: dict[ScoreVersion, Author] = {}
    for decision in decisions:
        if decision.produced_score_version is None:
            continue
        author = Author.USER if is_user_correction(decision) else Author.ACCEPTED_FIX
        authors[decision.produced_score_version] = author
    return authors


def _author(
    *, version: SavedScoreVersion, authors_by_decision: dict[ScoreVersion, Author]
) -> Author:
    """The saved cause counts; without one, the record that produced the version does."""
    if version.cause is not None:
        return _AUTHORS_BY_CAUSE[version.cause]
    return authors_by_decision.get(version.version, Author.UNKNOWN)


def automatic_entry(*, latest: SavedScoreVersion, shown_score: Score) -> HistoryEntry | None:
    """What the app shows differently from the latest saved version, if anything.

    The entry is numbered like the next version, so that the version before it is the latest.
    """
    changes = bar_changes(before=latest.score, after=shown_score)
    if not changes:
        return None
    return HistoryEntry(
        version=next_score_version(latest.version),
        made_at=latest.created_at,
        author=Author.AUTOMATIC,
        changes=changes,
    )


_AUTHORS_BY_CAUSE = {
    ScoreChangeCause.USER: Author.USER,
    ScoreChangeCause.UNDO: Author.UNDO,
    ScoreChangeCause.PAGE_RETRY: Author.PAGE_RETRY,
}
