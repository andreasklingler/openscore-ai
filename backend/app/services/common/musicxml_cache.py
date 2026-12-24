"""Keeps each job's last MusicXML in memory, because writing a long score takes seconds.

The review screen shows the file and the download hands out the same one.
"""

import threading
from collections import OrderedDict
from dataclasses import dataclass

from app.domain.jobs.job import (
    JobId,
)
from app.domain.part_sheets.review_layer import (
    ConfirmedPartSheet,
    score_with_sheet_words,
)
from app.domain.review.ai_solving.resolutions import (
    Resolution,
)
from app.domain.review.corrections.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
)
from app.domain.score.model.score import (
    Score,
)
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)

DEFAULT_CACHED_JOB_COUNT = 4
"""As many as the checks are kept for, see `review_check_cache.py`."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MusicXmlInputs:
    """Everything a job's MusicXML is made from."""

    score: Score
    """The stored score version."""
    accepted_decisions: tuple[RecordedDecision, ...]
    """The accepted fixes. A kept issue changes nothing in the file."""
    resolutions: tuple[Resolution, ...]
    part_sheets: tuple[ConfirmedPartSheet, ...]


def accepted_decisions_of(
    decisions: tuple[RecordedDecision, ...],
) -> tuple[RecordedDecision, ...]:
    """The accepted fixes among the decisions."""
    return tuple(decision for decision in decisions if decision.kind is DecisionKind.ACCEPT)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Entry:
    inputs: MusicXmlInputs
    musicxml: bytes


class MusicXmlCache:
    """The last MusicXML of each of the most recently shown jobs. Safe to use from threads.

    A deleted job's entry stays in memory until newer ones push it out.
    """

    def __init__(self, *, capacity: int = DEFAULT_CACHED_JOB_COUNT) -> None:
        """Keep the files of at most `capacity` jobs."""
        self._capacity = capacity
        self._entries: OrderedDict[JobId, _Entry] = OrderedDict()
        self._lock = threading.Lock()

    def musicxml_of(self, *, job_id: JobId, inputs: MusicXmlInputs) -> bytes:
        """The job's kept file if it was made from equal inputs, else a new one, which is kept."""
        with self._lock:
            entry = self._entries.get(job_id)
        # Compared and written outside the lock, so other jobs are served meanwhile. Entries
        # are immutable, and one that no longer fits is simply replaced.
        if entry is not None and entry.inputs == inputs:
            self._mark_as_shown(job_id)
            return entry.musicxml
        musicxml = musicxml_from_score(corrected_score_with_words(inputs))
        with self._lock:
            self._entries[job_id] = _Entry(inputs=inputs, musicxml=musicxml)
            self._entries.move_to_end(job_id)
            while len(self._entries) > self._capacity:
                self._entries.popitem(last=False)
        return musicxml

    def _mark_as_shown(self, job_id: JobId) -> None:
        with self._lock:
            if job_id in self._entries:
                self._entries.move_to_end(job_id)


def corrected_score_with_words(inputs: MusicXmlInputs) -> Score:
    """The score as shown and exported: corrected, with the words of the part sheets."""
    corrected_score = apply_automatic_corrections(
        score=inputs.score,
        decisions=inputs.accepted_decisions,
        resolutions=inputs.resolutions,
    ).score
    return score_with_sheet_words(score=corrected_score, sheets=inputs.part_sheets)
