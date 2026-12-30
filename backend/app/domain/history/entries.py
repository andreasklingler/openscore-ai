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
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    is_put_back,
    is_user_correction,
)
from app.domain.score.model.score import Score


class Author(StrEnum):
    """Who changed the score."""

    USER = "user"
    ACCEPTED_FIX = "accepted_fix"
    """A suggested fix the user accepted."""
    UNDO = "undo"
    PAGE_RETRY = "page_retry"
    SCAN = "scan"
    """An added scan was put into the score, or taken out of it."""
    AUTOMATIC = "automatic"
    """Changes the app makes while showing the score; no version holds them."""
    UNKNOWN = "unknown"
    """A change from before causes were saved, whose record is gone."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryEntry:
    """One change of the score."""

    version: ScoreVersion
    """The version the change made; of an automatic one, the version after the latest."""
    made_at: datetime | None
    """None for what the app changes while showing the score: no version holds it."""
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
    put_backs = _put_backs_by_version(decisions)
    entries: list[HistoryEntry] = []
    for before, after in pairwise(versions):
        score_before = _shown_before(saved=before.score, put_back=put_backs.get(after.version))
        changes = bar_changes(before=score_before, after=after.score)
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


def _put_backs_by_version(
    decisions: tuple[RecordedDecision, ...],
) -> dict[ScoreVersion, RecordedDecision]:
    """The records that put a bar back, by the version they made."""
    put_backs: dict[ScoreVersion, RecordedDecision] = {}
    for decision in filter(is_put_back, decisions):
        # An accept always has one; the check is for the type.
        if decision.produced_score_version is not None:
            put_backs[decision.produced_score_version] = decision
    return put_backs


def _shown_before(*, saved: Score, put_back: RecordedDecision | None) -> Score:
    """Before a put back, the bar may have shown more than was saved; the record keeps that."""
    if put_back is None:
        return saved
    score = saved
    for edit in put_back.accepted_edits[:-1]:
        score = apply_score_edit(score=score, edit=edit)
    return score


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
        made_at=None,
        author=Author.AUTOMATIC,
        changes=changes,
    )


_AUTHORS_BY_CAUSE = {
    ScoreChangeCause.USER: Author.USER,
    ScoreChangeCause.UNDO: Author.UNDO,
    ScoreChangeCause.PAGE_RETRY: Author.PAGE_RETRY,
    ScoreChangeCause.SCAN: Author.SCAN,
}
