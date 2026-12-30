"""Command-line evaluation run: `python -m app.evaluation.command.run_evaluation` from `backend/`.

`--model`, `--reasoning-effort` and `--temperature` override the transcription settings for
one run, so each setup to compare gets its own run and report without editing `.env`. The
value `unset` leaves the effort or the temperature out of the call, as an empty setting does.

Reads every sheet of the evaluation set (`OPENSCORE_EVALUATION_DIRECTORY`) with the app's own
reading code and settings, compares it with its answer key, prints a table and writes the
report to `results/` in the evaluation folder (docs/spec/modules/evaluation.md). It uses the
app database, so stored AI results are reused and a repeated run costs nothing. `--reads N`
reads the set N times and says how much the reads differ (see `repeated_reads`).

Not run in CI: it needs the real sheets and pays for new AI calls. An unexpected error in one
sheet stops the whole run with a traceback: it is a developer command, and a run with a broken
sheet should not produce totals that look comparable.
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import HIGHEST_TEMPERATURE, AppSettings, ReasoningEffortName, load_settings
from app.core.logging_setup import configure_logging
from app.evaluation.answers.evaluation_set import RESULTS_FOLDER_NAME, find_evaluation_sheets
from app.evaluation.reports.evaluation_report import (
    evaluation_report_from_outcomes,
    report_file_name,
)
from app.evaluation.reports.repeated_reads import (
    FIRST_READ_NUMBER,
    read_database_url,
    reads_summary_text,
)
from app.evaluation.reports.report_models import (
    EvaluationReport,
    EvaluationRunInfo,
    EvaluationTotals,
)
from app.evaluation.reports.report_table import report_table_text
from app.evaluation.runs.sheet_evaluation import SheetEvaluator, SheetOutcome, SkippedSheet
from app.evaluation.runs.survey_evaluation import SurveyEvaluator
from app.llm.calls.client import LlmClient, PromptVersion, ReasoningEffort
from app.llm.calls.reasoning_effort import reasoning_effort_from_setting
from app.llm.providers.unconfigured_client import create_llm_client_or_stand_in
from app.llm.transcription.lyrics.lyrics_request import lyrics_prompt_version
from app.llm.transcription.marks.marks_request import prompt_version_with_marks
from app.llm.transcription.notes.settings import transcription_settings_from_app_settings
from app.llm.transcription.notes.voiced_request import (
    transcription_schema_version,
    voiced_prompt_version,
)
from app.services.reading.transcription.sheet_transcription import SheetTranscriptionService
from app.services.survey.sheet_survey import SheetSurveyService
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
    upgrade_database_to_latest,
)

logger = logging.getLogger(__name__)

MISSING_DIRECTORY_MESSAGE = (
    "Set OPENSCORE_EVALUATION_DIRECTORY to the folder of the evaluation set "
    "(docs/spec/modules/evaluation.md)."
)
UNSET = "unset"
"""The command-line value that leaves the effort or the temperature out of the call."""
type Unset = Literal["unset"]
REASONING_EFFORT_CHOICES = (*(effort.value for effort in ReasoningEffort), UNSET)
"""The values `--reasoning-effort` accepts: the setting's efforts, or `unset`."""


type Temperature = Annotated[float, Field(ge=0, le=HIGHEST_TEMPERATURE)]
"""A temperature within the setting's bounds."""
MODEL_SETTING = "transcription_model"
REASONING_EFFORT_SETTING = "transcription_reasoning_effort"
TEMPERATURE_SETTING = "transcription_temperature"
OVERRIDDEN_SETTINGS = (MODEL_SETTING, REASONING_EFFORT_SETTING, TEMPERATURE_SETTING)
"""The `AppSettings` fields the command line can replace."""
MAXIMUM_READ_COUNT = 10
"""Every read pays for its own AI calls, so the number is bounded."""


class ReadCount(BaseModel):
    """How often the set is read, from the command line."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reads: int = Field(default=1, ge=1, le=MAXIMUM_READ_COUNT)


class SetupOverrides(BaseModel):
    """The transcription settings the command line replaces for one run; None keeps the setting.

    Validated like the settings themselves, because the command line is outside input.

    Attributes:
        model: The model that reads the pages.
        reasoning_effort: How long a reasoning model thinks before it answers; `unset` leaves
            it out of the call.
        temperature: The sampling temperature; `unset` leaves it out of the call.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str | None = Field(default=None, min_length=1)
    reasoning_effort: Unset | ReasoningEffortName | None = None
    temperature: Unset | Temperature | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationDependencies:
    """What an evaluation run reads with.

    Attributes:
        settings: The app settings: transcription, rule checks, page rendering, sheet budget.
        llm_client: Reads the pages that have no stored result.
        session_factory: Opens sessions on the database where this read's AI results are stored.
        read_number: Which read of a repeated run this is, counted from 1.
    """

    settings: AppSettings
    llm_client: LlmClient
    session_factory: sessionmaker[Session]
    read_number: int = FIRST_READ_NUMBER


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationRunResult:
    """What a run produced.

    Attributes:
        report: The numbers per sheet and in total.
        report_path: Where the report was written.
    """

    report: EvaluationReport
    report_path: Path


def _run_info(*, dependencies: EvaluationDependencies, started_at: datetime) -> EvaluationRunInfo:
    """Describe the setup of a run, as the report names it."""
    settings = dependencies.settings
    return EvaluationRunInfo(
        started_at=started_at,
        provider=dependencies.llm_client.provider,
        model=settings.transcription_model,
        prompt_version=_prompt_version_of_run(settings),
        schema_version=_schema_version_of_run(settings),
        reasoning_effort=reasoning_effort_from_setting(
            setting=settings.transcription_reasoning_effort
        ),
        temperature=settings.transcription_temperature,
        model_price=settings.llm_model_prices.get(settings.transcription_model),
        read_number=dependencies.read_number,
        survey_model=settings.survey_model,
        survey_reasoning_effort=settings.survey_reasoning_effort,
    )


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
        survey_evaluator=SurveyEvaluator(
            sheet_survey=SheetSurveyService(
                client=dependencies.llm_client, session_factory=dependencies.session_factory
            ),
            settings=dependencies.settings,
        ),
    )
    outcomes: list[SheetOutcome] = []
    for sheet in find_evaluation_sheets(evaluation_directory):
        logger.info("Evaluating sheet %s", sheet.name)
        outcome = await sheet_evaluator.evaluate_sheet(sheet)
        if isinstance(outcome, SkippedSheet):
            logger.error("Sheet %s skipped: %s", outcome.sheet_name, outcome.problem)
        outcomes.append(outcome)
    settings = dependencies.settings
    run_info = _run_info(dependencies=dependencies, started_at=started_at)
    report = evaluation_report_from_outcomes(
        run=run_info,
        outcomes=outcomes,
        survey_price=settings.llm_model_prices.get(settings.survey_model),
    )
    report_path = _write_report(report=report, evaluation_directory=evaluation_directory)
    return EvaluationRunResult(report=report, report_path=report_path)


def _prompt_version_of_run(settings: AppSettings) -> PromptVersion:
    """Name every prompt a page was read with."""
    transcription_settings = transcription_settings_from_app_settings(settings=settings)
    version = (
        prompt_version_with_marks(reading_choice=None, settings=transcription_settings)
        if settings.transcription_read_marks
        else voiced_prompt_version(reading_choice=None, settings=transcription_settings)
    )
    if settings.transcription_read_by_system:
        version = PromptVersion(f"{version}+by-system")
    if settings.transcription_read_lyrics:
        return PromptVersion(f"{version}+{lyrics_prompt_version(transcription_settings)}")
    return version


def _schema_version_of_run(settings: AppSettings) -> int:
    transcription_settings = transcription_settings_from_app_settings(settings=settings)
    return transcription_schema_version(settings=transcription_settings)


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


def setup_overrides_from_arguments(arguments: Sequence[str]) -> SetupOverrides:
    """Read the setup overrides from the command line; stop with a message if one is invalid."""
    parsed_arguments = _parsed_arguments(arguments)
    del parsed_arguments["reads"]
    try:
        return SetupOverrides.model_validate(parsed_arguments)
    except ValidationError as error:
        raise SystemExit(f"Invalid setup on the command line: {error}") from None


def read_count_from_arguments(arguments: Sequence[str]) -> int:
    """Read how often the set is read; stop with a message if the number is invalid."""
    try:
        read_count = ReadCount.model_validate({"reads": _parsed_arguments(arguments)["reads"]})
    except ValidationError as error:
        raise SystemExit(f"Invalid number of reads on the command line: {error}") from None
    return read_count.reads


def _parsed_arguments(arguments: Sequence[str]) -> dict[str, str | None]:
    parser = argparse.ArgumentParser(
        prog="python -m app.evaluation.command.run_evaluation",
        description="Read the evaluation set and compare it with its answer keys.",
    )
    parser.add_argument("--model", help="the model that reads the pages")
    parser.add_argument(
        "--reasoning-effort",
        choices=REASONING_EFFORT_CHOICES,
        help="how long the model thinks; unset leaves it out of the call",
    )
    parser.add_argument(
        "--temperature", help="the sampling temperature; unset leaves it out of the call"
    )
    parser.add_argument(
        "--reads", default="1", help="how often the set is read; each new read pays its AI calls"
    )
    return vars(parser.parse_args(arguments))


def settings_with_overrides(*, settings: AppSettings, overrides: SetupOverrides) -> AppSettings:
    """Replace the transcription settings the command line sets, keeping all others.

    `unset` becomes None, which leaves the effort or the temperature out of the call.
    """
    setting_updates: dict[str, str | float | None] = {}
    if overrides.model is not None:
        setting_updates[MODEL_SETTING] = overrides.model
    if overrides.reasoning_effort is not None:
        setting_updates[REASONING_EFFORT_SETTING] = _none_if_unset(overrides.reasoning_effort)
    if overrides.temperature is not None:
        setting_updates[TEMPERATURE_SETTING] = _none_if_unset(overrides.temperature)
    # The overrides are validated already, so copying without validation is safe. A unit test
    # checks that the setting names exist, because `model_copy` would accept any name.
    return settings.model_copy(update=setting_updates)


def _none_if_unset[OverrideValue: str | float](
    value: OverrideValue | Unset,
) -> OverrideValue | None:
    """Turn `unset` into None, the setting's "leave it out of the call"."""
    if value == UNSET:
        return None
    return value


def run_one_read(
    *, settings: AppSettings, evaluation_directory: Path, read_number: int
) -> EvaluationRunResult:
    """Evaluate the set once, with the database that stores this read's AI results."""
    database_url = settings.database_url
    if read_number > FIRST_READ_NUMBER:
        database_url = read_database_url(
            evaluation_directory=evaluation_directory, read_number=read_number
        )
    upgrade_database_to_latest(database_url)
    engine = create_database_engine(database_url)
    dependencies = EvaluationDependencies(
        settings=settings,
        llm_client=create_llm_client_or_stand_in(settings=settings),
        session_factory=create_session_factory(engine),
        read_number=read_number,
    )
    try:
        return asyncio.run(
            run_evaluation(
                dependencies=dependencies,
                evaluation_directory=evaluation_directory,
                started_at=datetime.now(tz=UTC),
            )
        )
    finally:
        engine.dispose()


def main(arguments: Sequence[str] = ()) -> None:
    """Run the evaluation with the app settings, print the table and say where the report is.

    Args:
        arguments: The command-line arguments after the program name; none keeps every setting.
    """
    overrides = setup_overrides_from_arguments(arguments)
    read_count = read_count_from_arguments(arguments)
    settings = settings_with_overrides(settings=load_settings(), overrides=overrides)
    configure_logging(settings=settings)
    evaluation_directory = require_evaluation_directory(settings)
    totals_per_read: list[EvaluationTotals] = []
    for read_number in range(FIRST_READ_NUMBER, read_count + 1):
        run_result = run_one_read(
            settings=settings,
            evaluation_directory=evaluation_directory,
            read_number=read_number,
        )
        totals_per_read.append(run_result.report.totals)
        # The table is the command's output, not a log line, so it goes to stdout on purpose.
        sys.stdout.write(report_table_text(run_result.report))
        sys.stdout.write(f"Report written to {run_result.report_path}\n")
    if read_count > 1:
        sys.stdout.write(reads_summary_text(totals_per_read))


if __name__ == "__main__":
    main(sys.argv[1:])
