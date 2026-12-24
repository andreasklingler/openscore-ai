"""Several reads of the same setup: where each read is stored and how much the reads differ.

A model does not answer the same way twice, so one read says little about a setup. The first
read uses the app database, like a run without repeats. Every further read has a database of its
own in the evaluation folder: it calls the AI once, and a repeated run costs nothing.
"""

import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.evaluation.answers.evaluation_set import (
    RESULTS_FOLDER_NAME,
)
from app.evaluation.reports.evaluation_report import (
    EvaluationTotals,
)

FIRST_READ_NUMBER = 1
"""Reads are counted from 1."""
READS_FOLDER_NAME = "reads"


def read_database_url(*, evaluation_directory: Path, read_number: int) -> str:
    """The database of a further read, in `results/reads/`, creating the folder if needed."""
    reads_directory = evaluation_directory / RESULTS_FOLDER_NAME / READS_FOLDER_NAME
    reads_directory.mkdir(parents=True, exist_ok=True)
    database_path = reads_directory / f"read-{read_number}.db"
    return f"sqlite:///{database_path.resolve().as_posix()}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _ComparedRate:
    """A rate of the totals that is compared between reads."""

    label: str
    of_totals: Callable[[EvaluationTotals], float | None]


COMPARED_RATES = (
    _ComparedRate(label="event errors", of_totals=lambda totals: totals.event_error_rate),
    _ComparedRate(label="pitch", of_totals=lambda totals: totals.pitch_accuracy),
    _ComparedRate(label="length", of_totals=lambda totals: totals.length_accuracy),
    _ComparedRate(
        label="wrong notes flagged",
        of_totals=lambda totals: totals.flag_score.all_checks.flagged_wrong_rate,
    ),
    _ComparedRate(
        label="false flags",
        of_totals=lambda totals: totals.flag_score.all_checks.false_flag_rate,
    ),
)


def reads_summary_text(totals_per_read: Sequence[EvaluationTotals]) -> str:
    """Give the mean and the range of each rate over the reads.

    Args:
        totals_per_read: The totals of each read, at least one.

    Returns:
        One line per rate; a rate no read has is "n/a".
    """
    lines = [f"Over {len(totals_per_read)} reads (mean, lowest to highest):"]
    for compared_rate in COMPARED_RATES:
        rates = [compared_rate.of_totals(totals) for totals in totals_per_read]
        known_rates = [rate for rate in rates if rate is not None]
        if not known_rates:
            lines.append(f"  {compared_rate.label}: n/a")
            continue
        partial_text = ""
        if len(known_rates) < len(rates):
            partial_text = f", from {len(known_rates)} reads only"
        lines.append(
            f"  {compared_rate.label}: {statistics.fmean(known_rates):.3f} "
            f"({min(known_rates):.3f} to {max(known_rates):.3f}){partial_text}"
        )
    return "\n".join(lines) + "\n"
