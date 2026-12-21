"""Command-line evaluation run: `python -m app.evaluation.run_evaluation` from `backend/`.

Reads every sheet of the evaluation set (`OPENSCORE_EVALUATION_DIRECTORY`) with the app's own
reading code and settings, compares it with its answer key, prints a table and writes the
report to `results/` in the evaluation folder (docs/spec/modules/evaluation.md). It uses the
app database, so stored AI results are reused and a repeated run costs nothing.

Not run in CI: it needs the real sheets and pays for new AI calls. An unexpected error in one
sheet stops the whole run with a traceback: it is a developer command, and a run with a broken
sheet should not produce totals that look comparable.
"""

import asyncio
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings, load_settings
from app.core.logging_setup import configure_logging
from app.evaluation.evaluation_report import (
    EvaluationReport,
    EvaluationRunInfo,
    evaluation_report_from_outcomes,
    report_file_name,
    report_table_text,
)
from app.evaluation.evaluation_set import RESULTS_FOLDER_NAME, find_evaluation_sheets
from app.evaluation.sheet_evaluation import SheetEvaluator, SheetOutcome, SkippedSheet
from app.llm.client import LlmClient
from app.llm.providers.unconfigured_client import create_llm_client_or_stand_in
from app.llm.transcription.output_schema import PAGE_TRANSCRIPTION_SCHEMA_VERSION
from app.llm.transcription.stage import TRANSCRIPTION_PROMPT_VERSION
from app.services.sheet_transcription import SheetTranscriptionService
from app.storage.database import (
    create_database_engine,
    create_session_factory,
    upgrade_database_to_latest,
)

logger = logging.getLogger(__name__)

MISSING_DIRECTORY_MESSAGE = (
    "Set OPENSCORE_EVALUATION_DIRECTORY to the folder of the evaluation set "
    "(docs/spec/modules/evaluation.md)."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationDependencies:
    """What an evaluation run reads with.

    Attributes:
        settings: The app settings: transcription, rule checks, page rendering, sheet budget.
        llm_client: Reads the pages that have no stored result.
        session_factory: Opens sessions on the app database, where AI results are stored.
    """

    settings: AppSettings
    llm_client: LlmClient
    session_factory: sessionmaker[Session]


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationRunResult:
    """What a run produced.

    Attributes:
        report: The numbers per sheet and in total.
        report_path: Where the report was written.
    """

    report: EvaluationReport
    report_path: Path


async def run_evaluation(
    *, dependencies: EvaluationDependencies, evaluation_directory: Path, started_at: datetime
) -> EvaluationRunResult:
    """Evaluate every sheet of the evaluation set, one at a time, and write the report.

    Args:
        dependencies: The settings, AI client and database to read with.
        evaluation_directory: The folder of the evaluation set.
        started_at: When the run started; names the report file.

    Returns:
        The report and the path it was written to.
    """
    sheet_evaluator = SheetEvaluator(
        sheet_transcription=SheetTranscriptionService(
            client=dependencies.llm_client, session_factory=dependencies.session_factory
        ),
        settings=dependencies.settings,
    )
    outcomes: list[SheetOutcome] = []
    for sheet in find_evaluation_sheets(evaluation_directory):
        logger.info("Evaluating sheet %s", sheet.name)
        outcome = await sheet_evaluator.evaluate_sheet(sheet)
        if isinstance(outcome, SkippedSheet):
            logger.error("Sheet %s skipped: %s", outcome.sheet_name, outcome.problem)
        outcomes.append(outcome)
    run_info = EvaluationRunInfo(
        started_at=started_at,
        provider=dependencies.llm_client.provider,
        model=dependencies.settings.transcription_model,
        prompt_version=TRANSCRIPTION_PROMPT_VERSION,
        schema_version=PAGE_TRANSCRIPTION_SCHEMA_VERSION,
    )
    report = evaluation_report_from_outcomes(run=run_info, outcomes=outcomes)
    report_path = _write_report(report=report, evaluation_directory=evaluation_directory)
    return EvaluationRunResult(report=report, report_path=report_path)


def _write_report(*, report: EvaluationReport, evaluation_directory: Path) -> Path:
    """Write the report as JSON into `results/`, creating the folder on the first run."""
    results_directory = evaluation_directory / RESULTS_FOLDER_NAME
    results_directory.mkdir(exist_ok=True)
    report_path = results_directory / report_file_name(report.run)
    report_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return report_path


def require_evaluation_directory(settings: AppSettings) -> Path:
    """Return the configured evaluation folder, or stop with a message saying what is wrong."""
    evaluation_directory = settings.evaluation_directory
    if evaluation_directory is None:
        raise SystemExit(MISSING_DIRECTORY_MESSAGE)
    if not evaluation_directory.is_dir():
        raise SystemExit(f"OPENSCORE_EVALUATION_DIRECTORY {evaluation_directory} is not a folder.")
    return evaluation_directory


def main() -> None:
    """Run the evaluation with the app settings, print the table and say where the report is."""
    settings = load_settings()
    configure_logging(settings=settings)
    evaluation_directory = require_evaluation_directory(settings)
    upgrade_database_to_latest(settings.database_url)
    engine = create_database_engine(settings.database_url)
    dependencies = EvaluationDependencies(
        settings=settings,
        llm_client=create_llm_client_or_stand_in(settings=settings),
        session_factory=create_session_factory(engine),
    )
    try:
        run_result = asyncio.run(
            run_evaluation(
                dependencies=dependencies,
                evaluation_directory=evaluation_directory,
                started_at=datetime.now(tz=UTC),
            )
        )
    finally:
        engine.dispose()
    # The table is the command's output, not a log line, so it goes to stdout on purpose.
    sys.stdout.write(report_table_text(run_result.report))
    sys.stdout.write(f"Report written to {run_result.report_path}\n")


if __name__ == "__main__":
    main()
