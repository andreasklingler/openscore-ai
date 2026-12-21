# Module: evaluation

[Back to overview](../README.md#principles)

How we measure how well the AI reads sheets, so prompt and model changes are
decided by numbers, not by impression. Nothing is trained: the evaluation only
runs the normal reading code on sheets whose correct transcription we know.

## The evaluation set

Lives **outside the repository** (real sheets are personal and may be under
copyright), in the folder named by the `evaluation_directory` setting
(`OPENSCORE_EVALUATION_DIRECTORY`, an optional field in `app/core/config.py`;
unset or empty, the command stops with a message saying how to set it):

```
evaluation/
├── <sheet-name>/
│   ├── sheet.pdf          the scan, as a user would upload it
│   └── answer.musicxml    the correct transcription, made by hand in MuseScore
└── results/               written by the evaluation run
```

- v1: one part with one voice per answer key. The reader rejects other files
  with a clear error naming the sheet.
- Start small: 3 to 10 sheets, a few pages each, mixing clean and messy ones.
- Every folder except `results/` and hidden ones (`.git`) is a sheet, run in
  name order. A folder
  missing one of its two files is skipped with an error line, never quietly
  left out.

Run it from `backend/` with `python -m app.evaluation.run_evaluation`. It
applies the database migrations first, prints the tables and the report's
path.

One run reads with one setup. To compare setups, run once per setup;
`--model`, `--reasoning-effort` (`none`, `minimal`, `low`, `medium`, `high`)
and `--temperature` override the transcription settings for that run only, so
`.env` stays as it is. The value `unset` leaves the effort or the temperature
out of the call, as an empty setting does. The overrides are validated like the settings
(`SetupOverrides`, Pydantic); an invalid one stops the command with a message.

## Flow

```mermaid
flowchart TD
    sheet[/sheet.pdf/]
    answer[/answer.musicxml/]
    read_sheet[Page preparation, then<br/>transcribe_sheet_pages, assembly]
    lines_t[compared_score_from_score]
    lines_a[compared_score_from_answer_key]
    compare[compare_scores]
    report[/Report: numbers per sheet<br/>and in total/]

    sheet --> read_sheet --> lines_t --> compare
    answer --> lines_a --> compare
    compare --> report
```

- **Same reading code as the app.** WP17 provides a job-independent service
  function, `transcribe_sheet_pages(request: SheetTranscriptionRequest)`. The
  request dataclass holds the page images, the transcription settings, the
  job id for logs, the `SheetBudget` and a progress listener; the AI client
  and the database sessions come from the service's constructor. It returns
  a `TranscribedPage` or `FailedPage` per page, the tokens used, and the sheet-level outcome (`all_pages_failed`,
  `no_music_found` or readable), so the worker and the runner share that
  check.
  - Request: `job_id`, `pages` (each a `SheetPage(page_number, png_bytes)`,
    at least one, page numbers unique), `settings`
    (`TranscriptionSettings`), `budget` (`SheetBudget`), `parallel_pages`
    (pages read at once; the request's default is 1, the worker and the runner
    pass `OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES`) and `progress`, a
    `PageProgressListener` protocol with `page_started(page_number)` and
    `page_finished(page)`; the default `IgnorePageProgress` does nothing.
    The worker's listener stores each page as `reading`, then `ok` or
    `failed`.
  - Constructor: `SheetTranscriptionService(client, session_factory)`. Each
    new AI result is committed in its own transaction right after the call.
  - Result: `SheetTranscriptionResult(pages, tokens_used, readability)`;
    `readability` is `readable`, `all_pages_failed` or `no_music_found`.
    The caller assembles readable sheets with `SHEET_PART_IDENTITY` (`P1`).
  - Code: `app/services/sheet_transcription.py`.

  The worker wraps it with job state; the runner calls it directly. The runner
  creates a fresh `JobId` per sheet run only to tag log lines; no job rows are
  written.
- **Stored AI results are reused.** The runner uses the app database from the
  normal settings (migrations applied), so a second run with the same model
  and prompt costs nothing. A new prompt version or model means new calls, on
  purpose.
- Rule checks run with the same `RuleCheckSettings` as the app, from config.
  The note head check is not a rule check and is not counted here; its
  numbers come with `note_head_flags`.
- Pages are prepared with the worker's `page_images_from_pdf` and settings, so
  page image hashes, and with them stored AI results, match the app's. A page
  larger than the page size limit fails the sheet with `pdf_unreadable`, as in
  the worker.
- Each sheet gets its own in-memory `SheetBudget` of `sheet_token_limit`.

## Comparison level

Comparison has its own small types, because answer keys have no boxes,
confidence or element ids, and the `Score` must not get fake ones.

| Type | Fields |
|---|---|
| `ComparedEvent` | kind (note or rest), pitch (notes only), length as a `Fraction` |
| `ComparedVoiceLine` | voice number, events in order |
| `ComparedScore` | measure count, voice lines (each voice number once) |

- `compared_score_from_score(score)` in `domain/score_comparison.py`: uses the
  timed events, so a full-measure rest gets the measure's real length.
- `compared_score_from_answer_key(musicxml_bytes)` in `evaluation/answer_key.py`:
  reads the MuseScore file with music21; `<rest measure="yes">` gets the
  measure's length. Anything beyond one part on one staff with one voice of
  notes and rests (more parts or staves, a second voice, chords, grace notes,
  microtones) or an unreadable file raises `InvalidAnswerKeyError` naming the
  problem; the runner adds the sheet name.
- Ties are ignored in v1: tied notes stay separate events, as written.

## How voice lines are compared

`compare_scores(transcribed, answer_key) -> ScoreComparison`, pure, in
`domain/score_comparison.py`. Both sides are `ComparedScore`s. `ScoreComparison`
holds the raw counts (edit distance, answer-key events, aligned pairs, equal
lengths, aligned note pairs, equal pitches, measure count difference), with
the per-sheet rates as methods that return `None` for "n/a"; the runner pools
the counts for the totals.

1. Lines are paired by voice number (one part in v1). A line without a partner
   counts fully as insertions or deletions.
2. Each pair is aligned with an edit distance (insert, delete, substitute; all
   cost 1). Two events are equal when kind, pitch and length match. Among
   alignments of equal cost, prefer substitution, then deletion, then
   insertion, taking the steps while walking back from the end of both lines,
   so results are repeatable.
3. Aligned pairs are the matched and substituted pairs.

| Measure | Per sheet | Total |
|---|---|---|
| `event_error_rate` | edit distance / answer-key events (0 is perfect) | total edit distance / total answer-key events |
| `pitch_accuracy` | equal pitches / aligned note pairs | pooled over all aligned note pairs |
| `length_accuracy` | equal lengths / aligned pairs | pooled over all aligned pairs |
| `measure_count_difference` | transcribed minus answer-key measures | sum of absolute differences |
| `flagged_issue_count` | issues raised by the rule checks | sum |
| `note_head_flags` (planned) | per threshold pair of the [note head check](note-head-check.md#tuning-and-open-points): flagged notes whose pitch differs from the answer key (hits), flagged notes that match (false flags), unflagged notes that differ (misses), over aligned note pairs | sums |

With no aligned pairs, an accuracy is reported as "n/a", not 0.

**Failed sheets** use the `JobFailureReason` codes `pdf_unreadable`,
`all_pages_failed` (also when every page ran out of budget) and
`no_music_found`. They count as `event_error_rate = 1.0`: their answer-key
events are added to the total edit distance and total events, and they are
left out of the other measures. The report lists them with their code, so
totals stay comparable between runs. Pages that failed inside an otherwise
readable sheet are simply missing, so their events count as deletions. An
answer key the reader rejects skips that sheet with an error line; the run
goes on.

## Parts and where they live

| Part | Where |
|---|---|
| Comparison types, `compared_score_from_score`, `compare_scores` | `domain/score_comparison.py` (pure) |
| Answer key reader | `evaluation/answer_key.py`, the one other module allowed to import music21 (same file-level suppression; WP18 updates the notes in `backend/pyproject.toml` and `app/exporters/__init__.py`) |
| Evaluation set on disk (sheet folders, file names) | `evaluation/evaluation_set.py` |
| One sheet: read, compare, count issues; `ComparedSheet`, `FailedSheet`, `SkippedSheet` | `evaluation/sheet_evaluation.py` |
| Report models (Pydantic, the JSON file), totals, file name, table | `evaluation/evaluation_report.py` |
| Reading time, tokens and cost per page | `evaluation/reading_cost.py` |
| Runner, command line and its setup overrides | `evaluation/run_evaluation.py` |

`evaluation/` is a top-level layer next to `services/`: it may use `services`,
`llm`, `storage` and `domain`, and nothing imports it.

## Report

- Printed as two tables (reading quality, then reading time and cost per
  page), under a line naming the setup, and written to
  `results/<date>T<time>-<model>[-<effort>]-<prompt version>.json` in the
  evaluation folder, with `/`, `:` and spaces in names replaced by `-`; the
  start time is UTC with seconds, e.g.
  `2026-12-21T18-04-05-gpt-6.2-sol-low-transcription-v2.json`. The effort is in
  the name only when one was sent. Never written into the repository.
- JSON layout (`EvaluationReport`): `run` (start time, provider, model, prompt
  version, schema version, reasoning effort, temperature, model price; the
  last three `null` when not set), `compared_sheets` (the per-sheet measures,
  tokens and `reading`), `failed_sheets` (failure code, answer-key events,
  tokens, `reading`), `skipped_sheet_names` and `totals` (with `reading` over
  every read page). Rates are `null` for "n/a".
- Holds numbers only, plus the setup and tokens used per sheet. Logs name only
  sheet folders and numbers, never page images or AI output.

### Reading time and cost

`reading` is a `ReadingCostSummary` (`evaluation/reading_cost.py`), built from
the `PageReadingCost` of each page that has an AI answer. The transcription
service returns these in `SheetTranscriptionResult.page_costs`: page number,
input and output tokens and call duration of the successful attempt, and
whether the answer came from the store.

| Field | Meaning |
|---|---|
| `read_page_count` | pages with an AI answer, stored or new; failed pages are left out |
| `timed_page_count` | of those, pages whose call duration is known |
| `input_tokens`, `output_tokens` | summed over the read pages |
| `seconds_per_page` | mean call duration over the timed pages |
| `tokens_per_page` | mean input plus output tokens over the read pages |
| `cost_per_page_usd` | mean cost over the read pages at the model's price |

- A stored answer keeps the tokens and duration of the call that made it, so
  a repeated run reports what the setup costs per page while paying nothing.
  What the run itself paid stays in `tokens_used` (new calls, failed attempts
  included). Failed attempts are not in `reading`.
- `seconds_per_page` is the duration of one call. With parallel pages
  (`OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES`) a sheet takes less wall-clock time
  than its pages' seconds added up.
- Answers stored before durations were recorded have none: they count in the
  tokens and cost but not in `seconds_per_page`.
- Prices come from the `llm_model_prices` setting
  (`OPENSCORE_LLM_MODEL_PRICES`, JSON: model name to
  `input_usd_per_million_tokens` and `output_usd_per_million_tokens`, a
  `ModelPrice` in `app/core/config.py`). Nothing is assumed, because prices
  change: a model without a price gets `cost_per_page_usd = null`. The price
  used is written into the report's `run`. Cached-input discounts are not
  counted, so the cost is an upper bound.
- Averages are `null` ("n/a") when there is nothing to average over.

## Tests

- Unit tests use small hand-written MusicXML and synthetic scores, never real
  sheets.
- The runner (WP26) is tested with a fake `LlmClient` and a temporary
  evaluation folder holding synthetic files; it counts toward coverage like
  any app code.

## When to run it

- Before merging any change to the prompt, the output schema or the model
  setting. The PR description quotes the total numbers, old vs new.
- Not in CI: it needs the real sheets and costs money on new prompts.
