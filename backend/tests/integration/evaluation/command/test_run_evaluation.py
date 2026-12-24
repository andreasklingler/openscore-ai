import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PIL import ImageDraw

from app.core.config import (
    AppSettings,
    ModelPrice,
)
from app.domain.jobs.job import (
    JobFailureReason,
)
from app.evaluation.command.run_evaluation import (
    OVERRIDDEN_SETTINGS,
    EvaluationDependencies,
    EvaluationRunResult,
    main,
    read_count_from_arguments,
    require_evaluation_directory,
    run_evaluation,
    settings_with_overrides,
    setup_overrides_from_arguments,
)
from app.evaluation.reports.evaluation_report import (
    EvaluationReport,
    report_table_text,
)
from app.llm.calls.client import (
    LlmClient,
    LlmResponse,
    ReasoningEffort,
)
from app.llm.calls.errors import (
    LlmRefusalError,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from tests.support.overlapping_llm_client import OverlappingLlmClient
from tests.support.sample_pdfs import (
    BLACK,
    blank_page,
    page_with_ink_box,
    pdf_from_pages,
    pdf_with_ink_pages,
)
from tests.support.scripted_llm_client import (
    SCRIPTED_TOKENS_PER_CALL,
    SCRIPTED_USAGE,
    ScriptedLlmClient,
    empty_page_response,
)
from tests.unit.llm.transcription.sample_outputs import sample_note_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_voice_measure_output,
    sample_voiced_page_output,
)

STARTED_AT = datetime(2026, 12, 21, 18, 4, 5, tzinfo=UTC)
REPORT_FILE_NAME = "2026-12-21T18-04-05-gpt-6.2-sol-transcription-v4.json"

# The note of `sample_one_note_page`, the scripted client's default answer: one quarter F#4.
ONE_NOTE_ANSWER_KEY = b"""<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Flute</part-name></score-part></part-list>
  <part id="P1"><measure number="1">
    <attributes><divisions>1</divisions></attributes>
    <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch>
      <duration>1</duration><voice>1</voice><type>quarter</type></note>
  </measure></part>
</score-partwise>
"""
# A second part without measures: parts with different measure counts are rejected.
UNEQUAL_MEASURES_ANSWER_KEY = ONE_NOTE_ANSWER_KEY.replace(
    b"</part-list>", b'<score-part id="P2"><part-name>Oboe</part-name></score-part></part-list>'
).replace(b"</score-partwise>", b'<part id="P2"></part></score-partwise>')
ONE_NOTE_DUET_ANSWER_KEY = ONE_NOTE_ANSWER_KEY.replace(
    b"</part-list>", b'<score-part id="P2"><part-name>Oboe</part-name></score-part></part-list>'
).replace(
    b"</score-partwise>",
    b'<part id="P2"><measure number="1"><attributes><divisions>1</divisions></attributes>'
    b"<note><pitch><step>A</step><octave>4</octave></pitch><duration>1</duration>"
    b"<voice>1</voice><type>quarter</type></note></measure></part></score-partwise>",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def pdf_with_another_image() -> bytes:
    # A page that differs from the other sample pages, so its stored result is its own.
    page = page_with_ink_box()
    ImageDraw.Draw(page).rectangle(xy=(600, 700, 649, 749), fill=BLACK)
    return pdf_from_pages(pages=[page])


def add_sheet(*, evaluation_directory: Path, name: str, files: dict[str, bytes]) -> None:
    sheet_folder = evaluation_directory / name
    sheet_folder.mkdir(parents=True)
    for file_name, content in files.items():
        (sheet_folder / file_name).write_bytes(content)


@pytest.fixture
def evaluation_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "evaluation"
    add_sheet(
        evaluation_directory=directory,
        name="a-readable",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": ONE_NOTE_ANSWER_KEY,
        },
    )
    add_sheet(
        evaluation_directory=directory,
        name="b-unequal-measures",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": UNEQUAL_MEASURES_ANSWER_KEY,
        },
    )
    add_sheet(
        evaluation_directory=directory,
        name="c-not-a-pdf",
        files={"sheet.pdf": b"not a pdf", "answer.musicxml": ONE_NOTE_ANSWER_KEY},
    )
    add_sheet(
        evaluation_directory=directory,
        name="d-refused",
        files={"sheet.pdf": pdf_with_another_image(), "answer.musicxml": ONE_NOTE_ANSWER_KEY},
    )
    add_sheet(
        evaluation_directory=directory,
        name="e-without-answer",
        files={"sheet.pdf": pdf_with_ink_pages(page_count=1)},
    )
    return directory


def refusal() -> LlmRefusalError:
    return LlmRefusalError(message="refused", usage=SCRIPTED_USAGE)


async def evaluate(
    *, app_settings: AppSettings, client: LlmClient, evaluation_directory: Path
) -> EvaluationRunResult:
    engine = create_database_engine(app_settings.database_url)
    dependencies = EvaluationDependencies(
        settings=app_settings.model_copy(update={"transcription_max_attempts": 1}),
        llm_client=client,
        session_factory=create_session_factory(engine),
    )
    try:
        return await run_evaluation(
            dependencies=dependencies,
            evaluation_directory=evaluation_directory,
            started_at=STARTED_AT,
        )
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_each_sheet_is_compared_failed_or_skipped_and_the_report_is_written(
    app_settings: AppSettings, evaluation_directory: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Sheets run in name order: "a-readable" reads with the default answer, "d-refused" is
    # refused. "b-unequal-measures" is skipped before its page is read.
    client = ScriptedLlmClient(outcomes=[ScriptedLlmClient().then, refusal()])

    run_result = await evaluate(
        app_settings=app_settings, client=client, evaluation_directory=evaluation_directory
    )

    report = run_result.report
    [readable] = report.compared_sheets
    assert readable.sheet_name == "a-readable"
    assert readable.event_error_rate == 0
    assert readable.pitch_accuracy == 1
    assert readable.measure_count_difference == 0
    assert readable.tokens_used == SCRIPTED_TOKENS_PER_CALL
    assert [(sheet.sheet_name, sheet.failure_reason) for sheet in report.failed_sheets] == [
        ("c-not-a-pdf", JobFailureReason.PDF_UNREADABLE),
        ("d-refused", JobFailureReason.ALL_PAGES_FAILED),
    ]
    assert report.skipped_sheet_names == ("b-unequal-measures", "e-without-answer")
    assert "Sheet e-without-answer skipped: missing answer.musicxml" in caplog.messages
    assert any("different measure counts" in message for message in caplog.messages)
    # Two failed sheets of one event each count fully; the readable sheet adds none.
    assert report.totals.event_error_rate == 2 / 3
    assert report.totals.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert run_result.report_path == evaluation_directory / "results" / REPORT_FILE_NAME
    written_report = EvaluationReport.model_validate_json(run_result.report_path.read_text())
    assert written_report == report


@pytest.mark.anyio
async def test_the_pages_of_a_sheet_are_read_at_once_as_in_the_app(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    evaluation_directory = tmp_path / "evaluation"
    two_different_pages = pdf_from_pages(pages=[page_with_ink_box(), blank_page()])
    add_sheet(
        evaluation_directory=evaluation_directory,
        name="two-pages",
        files={"sheet.pdf": two_different_pages, "answer.musicxml": ONE_NOTE_ANSWER_KEY},
    )
    client = OverlappingLlmClient()

    await evaluate(
        app_settings=app_settings, client=client, evaluation_directory=evaluation_directory
    )

    assert client.most_calls_at_once == 2


@pytest.mark.anyio
async def test_the_rule_checks_count_the_issues_of_the_readable_sheet(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    run_result = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    # The scripted page prints neither a clef nor a time signature in its first measure.
    readable = run_result.report.compared_sheets[0]
    assert readable.sheet_name == "a-readable"
    assert readable.flagged_issue_count == 2


@pytest.mark.anyio
async def test_a_second_run_reads_stored_results_without_calling_the_ai(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )
    second_client = ScriptedLlmClient()

    second_run = await evaluate(
        app_settings=app_settings, client=second_client, evaluation_directory=evaluation_directory
    )

    assert second_client.requests == []
    assert second_run.report.totals.tokens_used == 0
    assert len(second_run.report.compared_sheets) == 2


@pytest.mark.anyio
async def test_a_sheet_whose_pages_hold_no_music_fails_with_no_music_found(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    evaluation_directory = tmp_path / "evaluation"
    add_sheet(
        evaluation_directory=evaluation_directory,
        name="blank",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": ONE_NOTE_ANSWER_KEY,
        },
    )

    run_result = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(then=empty_page_response()),
        evaluation_directory=evaluation_directory,
    )

    [failed_sheet] = run_result.report.failed_sheets
    assert failed_sheet.failure_reason == JobFailureReason.NO_MUSIC_FOUND
    assert failed_sheet.tokens_used == SCRIPTED_TOKENS_PER_CALL


@pytest.mark.anyio
async def test_a_sheet_with_two_answer_key_parts_read_as_one_is_compared_per_part(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    # The AI reads only one staff, so one part; the answer key's second part counts as all
    # missed, and with fewer parts than the answer key the one system has a wrong part mapping.
    evaluation_directory = tmp_path / "evaluation"
    add_sheet(
        evaluation_directory=evaluation_directory,
        name="duet",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": ONE_NOTE_DUET_ANSWER_KEY,
        },
    )

    run_result = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    [duet] = run_result.report.compared_sheets
    first_part, second_part = duet.parts
    assert (first_part.answer_key_part_name, first_part.event_error_rate) == ("Flute", 0)
    assert (second_part.transcribed_part_name, second_part.event_error_rate) == (None, 1.0)
    assert duet.event_error_rate == 0.5
    assert duet.part_mapping.system_count == 1
    assert duet.part_mapping.correctly_mapped_system_count == 0
    assert "Part mapping right on 0 of 1 systems" in report_table_text(run_result.report)


def test_the_command_stops_with_a_hint_without_an_evaluation_directory(
    app_settings: AppSettings,
) -> None:
    settings = app_settings.model_copy(update={"evaluation_directory": None})

    with pytest.raises(SystemExit, match="Set OPENSCORE_EVALUATION_DIRECTORY"):
        require_evaluation_directory(settings)


def test_the_command_stops_when_the_evaluation_directory_does_not_exist(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    settings = app_settings.model_copy(update={"evaluation_directory": tmp_path / "typo"})

    with pytest.raises(SystemExit, match="is not a folder"):
        require_evaluation_directory(settings)


def test_the_command_prints_the_table_and_where_the_report_is(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    # An empty evaluation set and no API key: nothing is read, the report has only totals.
    monkeypatch.chdir(tmp_path)
    evaluation_directory = tmp_path / "evaluation"
    evaluation_directory.mkdir()
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", str(evaluation_directory))
    monkeypatch.setenv("OPENSCORE_DATABASE_URL", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("OPENSCORE_OPENAI_API_KEY", "")

    main()

    printed = capsys.readouterr().out
    assert "TOTAL" in printed
    assert "Report written to" in printed
    [report_path] = (evaluation_directory / "results").iterdir()
    assert json.loads(report_path.read_text())["totals"]["event_error_rate"] is None


@pytest.mark.anyio
async def test_a_second_run_reports_the_time_and_tokens_of_the_stored_answers(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    first_run = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    second_run = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    first_reading = first_run.report.compared_sheets[0].reading
    second_reading = second_run.report.compared_sheets[0].reading
    assert first_reading.read_page_count == 1
    assert first_reading.tokens_per_page == SCRIPTED_TOKENS_PER_CALL
    assert first_reading.timed_page_count == 1
    assert second_reading == first_reading
    assert second_run.report.totals.tokens_used == 0


@pytest.mark.anyio
async def test_the_report_names_effort_temperature_and_price_of_the_setup(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    price = ModelPrice(input_usd_per_million_tokens=2, output_usd_per_million_tokens=10)
    settings = app_settings.model_copy(
        update={
            "transcription_reasoning_effort": "low",
            "transcription_temperature": 0.0,
            "llm_model_prices": {app_settings.transcription_model: price},
        }
    )

    run_result = await evaluate(
        app_settings=settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    run_info = run_result.report.run
    assert run_info.reasoning_effort is ReasoningEffort.LOW
    assert run_info.temperature == 0.0
    assert run_info.model_price == price
    assert run_result.report.totals.reading.cost_per_page_usd is not None
    assert (
        run_result.report_path.name == "2026-12-21T18-04-05-gpt-6.2-sol-low-transcription-v4.json"
    )


def test_command_line_overrides_replace_only_the_setup_they_name(
    app_settings: AppSettings,
) -> None:
    overrides = setup_overrides_from_arguments(
        ["--model", "gpt-6.3-astra", "--reasoning-effort", "minimal", "--temperature", "0"]
    )

    settings = settings_with_overrides(settings=app_settings, overrides=overrides)

    assert settings.transcription_model == "gpt-6.3-astra"
    assert settings.transcription_reasoning_effort == "minimal"
    assert settings.transcription_temperature == 0.0
    assert settings.sheet_token_limit == app_settings.sheet_token_limit


def test_without_command_line_overrides_the_settings_stay(app_settings: AppSettings) -> None:
    overrides = setup_overrides_from_arguments([])

    assert settings_with_overrides(settings=app_settings, overrides=overrides) == app_settings


@pytest.mark.parametrize(
    "arguments",
    [
        ["--temperature", "3"],
        ["--temperature", "warm"],
        ["--model", ""],
        ["--reasoning-effort", "extreme"],
    ],
)
def test_an_invalid_command_line_setup_stops_the_command(arguments: list[str]) -> None:
    with pytest.raises(SystemExit):
        setup_overrides_from_arguments(arguments)


def test_the_command_takes_the_setup_from_the_command_line(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    evaluation_directory = tmp_path / "evaluation"
    evaluation_directory.mkdir()
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", str(evaluation_directory))
    monkeypatch.setenv("OPENSCORE_DATABASE_URL", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("OPENSCORE_OPENAI_API_KEY", "")

    main(["--model", "gpt-6.3-astra", "--reasoning-effort", "high"])

    assert "Model gpt-6.3-astra" in capsys.readouterr().out
    [report_path] = (evaluation_directory / "results").iterdir()
    assert "gpt-6.3-astra-high" in report_path.name


def test_unset_on_the_command_line_leaves_effort_and_temperature_out_of_the_call(
    app_settings: AppSettings,
) -> None:
    settings = app_settings.model_copy(
        update={"transcription_reasoning_effort": "high", "transcription_temperature": 0.0}
    )
    overrides = setup_overrides_from_arguments(
        ["--reasoning-effort", "unset", "--temperature", "unset"]
    )

    overridden_settings = settings_with_overrides(settings=settings, overrides=overrides)

    assert overridden_settings.transcription_reasoning_effort is None
    assert overridden_settings.transcription_temperature is None


def test_every_overridden_setting_is_a_setting() -> None:
    assert set(OVERRIDDEN_SETTINGS) <= set(AppSettings.model_fields)


@pytest.mark.anyio
async def test_the_report_says_how_the_flags_fit_the_wrong_notes(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    run_result = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    # The one note is right, and the issues of its bar flag it, so that flag is false.
    all_checks = run_result.report.compared_sheets[0].flag_score.all_checks
    assert all_checks.wrong_event_count == 0
    assert all_checks.flagged_event_count == 1
    assert all_checks.false_flag_rate == 1.0
    assert "2 of 2 flags false (1.000)" in report_table_text(run_result.report)


def test_several_reads_are_stored_apart_and_summed_up(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    evaluation_directory = tmp_path / "evaluation"
    evaluation_directory.mkdir()
    monkeypatch.setenv("OPENSCORE_EVALUATION_DIRECTORY", str(evaluation_directory))
    monkeypatch.setenv("OPENSCORE_DATABASE_URL", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("OPENSCORE_OPENAI_API_KEY", "")

    add_sheet(
        evaluation_directory=evaluation_directory,
        name="a-readable",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": ONE_NOTE_ANSWER_KEY,
        },
    )
    client = ScriptedLlmClient()

    def scripted_client(*, settings: AppSettings) -> LlmClient:
        return client

    monkeypatch.setattr(
        "app.evaluation.command.run_evaluation.create_llm_client_or_stand_in", scripted_client
    )

    main(["--reads", "2"])
    calls_of_first_run = len(client.requests)
    main(["--reads", "2"])

    assert calls_of_first_run == 2
    assert len(client.requests) == calls_of_first_run

    printed = capsys.readouterr().out
    assert "Over 2 reads (mean, lowest to highest):" in printed
    assert "  pitch: 1.000 (1.000 to 1.000)" in printed
    assert (evaluation_directory / "results" / "reads" / "read-2.db").is_file()
    report_names = sorted(path.name for path in (evaluation_directory / "results").glob("*.json"))
    assert len(report_names) >= 2
    assert any(name.endswith("-read2.json") for name in report_names)


@pytest.mark.parametrize("read_count", ["0", "11", "twice"])
def test_an_invalid_number_of_reads_stops_the_command(read_count: str) -> None:
    with pytest.raises(SystemExit):
        read_count_from_arguments(["--reads", read_count])


@pytest.mark.anyio
async def test_each_compared_sheet_is_surveyed_and_the_report_says_how_well(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    client = ScriptedLlmClient()

    run_result = await evaluate(
        app_settings=app_settings, client=client, evaluation_directory=evaluation_directory
    )

    # The scripted survey finds no staves, so the one performer of each key is missed.
    totals = run_result.report.totals.survey
    assert totals.surveyed_sheet_count == len(run_result.report.compared_sheets)
    assert totals.found_performer_count == 0
    assert totals.performer_count == totals.surveyed_sheet_count
    assert "0 of 2 performers found" in report_table_text(run_result.report)


@pytest.mark.anyio
async def test_a_failed_survey_leaves_the_sheet_compared(
    app_settings: AppSettings, evaluation_directory: Path
) -> None:
    client = ScriptedLlmClient(survey_outcome=refusal())

    run_result = await evaluate(
        app_settings=app_settings, client=client, evaluation_directory=evaluation_directory
    )

    assert run_result.report.compared_sheets[0].survey is None
    assert run_result.report.totals.survey.surveyed_sheet_count == 0


@pytest.mark.anyio
async def test_part_sheets_of_a_sheet_are_read_compared_and_reported_on_their_own(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    evaluation_directory = tmp_path / "evaluation"
    add_sheet(
        evaluation_directory=evaluation_directory,
        name="with-parts",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": ONE_NOTE_ANSWER_KEY,
        },
    )
    parts_folder = evaluation_directory / "with-parts" / "parts"
    parts_folder.mkdir()
    (parts_folder / "flute.pdf").write_bytes(pdf_with_another_image())
    (parts_folder / "broken.pdf").write_bytes(b"not a pdf")

    run_result = await evaluate(
        app_settings=app_settings,
        client=ScriptedLlmClient(),
        evaluation_directory=evaluation_directory,
    )

    [compared] = run_result.report.compared_sheets
    assert compared.tokens_used == 2 * SCRIPTED_TOKENS_PER_CALL
    assert compared.flag_score.part_sheet_check is not None
    assert compared.flag_score.part_sheet_check.flagged_event_count == 0
    assert "part sheets alone" in report_table_text(run_result.report)
    assert "Part sheets: 1 compared, 1 not used" in report_table_text(run_result.report)
    totals = run_result.report.totals.flag_score
    assert (totals.part_sheet_count, totals.unused_part_sheet_count) == (1, 1)


def two_note_response(*, second_pitch: str) -> LlmResponse:
    """A page with a quarter F#4 and a second quarter of the given pitch."""
    notes = [sample_note_output(), {**sample_note_output(), "pitch": second_pitch}]
    measure = sample_one_voice_measure_output(events=notes)
    page = sample_voiced_page_output(measures=[measure])
    return LlmResponse(output_text=json.dumps(page), usage=SCRIPTED_USAGE)


# The page reads F#4 F#4 where the music says F#4 F4, as the part sheet reads it.
TWO_NOTE_ANSWER_KEY = ONE_NOTE_ANSWER_KEY.replace(
    b"</note>",
    b"</note><note><pitch><step>F</step><octave>4</octave></pitch>"
    b"<duration>1</duration><voice>1</voice><type>quarter</type></note>",
)


@pytest.mark.anyio
async def test_a_differing_part_sheet_flags_the_note_in_its_own_counts(
    app_settings: AppSettings, tmp_path: Path
) -> None:
    evaluation_directory = tmp_path / "evaluation"
    add_sheet(
        evaluation_directory=evaluation_directory,
        name="misread",
        files={
            "sheet.pdf": pdf_with_ink_pages(page_count=1),
            "answer.musicxml": TWO_NOTE_ANSWER_KEY,
        },
    )
    parts_folder = evaluation_directory / "misread" / "parts"
    parts_folder.mkdir()
    (parts_folder / "flute.pdf").write_bytes(pdf_with_another_image())
    client = ScriptedLlmClient(
        outcomes=[two_note_response(second_pitch="F#4"), two_note_response(second_pitch="F4")]
    )

    run_result = await evaluate(
        app_settings=app_settings, client=client, evaluation_directory=evaluation_directory
    )

    [compared] = run_result.report.compared_sheets
    check = compared.flag_score.part_sheet_check
    assert check is not None
    assert (check.wrong_event_count, check.flagged_wrong_event_count) == (1, 1)
