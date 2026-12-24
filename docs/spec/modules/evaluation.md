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
│   ├── answer.musicxml    the correct transcription, made by hand in MuseScore
│   └── parts/*.pdf        optional part sheets, named after their part
└── results/               written by the evaluation run
```

- One or more parts per answer key, in score order, written as on the sheet:
  a part per singer, two singers on one staff as one part with two voices, or
  a keyboard part on two or three staves. Up to two voices per staff; chords
  are allowed. All parts must have the same number of measures. The reader
  rejects other files with a clear error naming the sheet.
- Start small: 3 to 10 sheets, a few pages each, mixing clean and messy ones.
- Every folder except `results/` and hidden ones (`.git`) is a sheet, run in
  name order. A folder
  missing one of its two files is skipped with an error line, never quietly
  left out.

Run it from `backend/` with `python -m app.evaluation.command.run_evaluation`. It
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
    read_sheet[Page preparation, then<br/>transcribe_whole_sheet, assembly]
    lines_t[compared_score_from_score]
    systems[compared_systems_from_score]
    lines_a[compared_score_from_answer_key]
    singers[compared_scores_per_singer]
    compare[compare_scores]
    mapping[compare_part_mapping]
    report[/Report: numbers per sheet,<br/>per part and in total/]

    sheet --> read_sheet --> lines_t --> singers
    read_sheet --> systems --> mapping
    singers --> compare
    singers --> mapping
    answer --> lines_a --> singers
    compare --> report
    mapping --> report
```

- **Same reading code as the app.** WP17 provides a job-independent service
  function, `transcribe_whole_sheet(request: SheetTranscriptionRequest)`. The
  request dataclass holds the page images, the transcription settings, the
  job id for logs, the `SheetBudget`, the confirmed reading choice and a
  progress listener; the AI client
  and the database sessions come from the service's constructor. It only
  reads: it returns each page as read (or a `FailedPage`) and the tokens used.
  The worker and the runner then share the sheet-level check
  (`all_pages_failed`, `no_music_found` or readable) and
  `score_from_read_pages` (`app/services/reading/arrangement/sheet_arrangement.py`).
  - Request: `job_id`, `pages` (each a `SheetPage(page_number, png_bytes,
    page_layout)`, at least one, page numbers unique), `settings`
    (`TranscriptionSettings`), `budget` (`SheetBudget`), `parallel_pages`
    (pages read at once; the request's default is 1, the worker and the runner
    pass `OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES`) and `progress`, a
    `PageProgressListener` protocol with `page_started(page_number)` and
    `page_finished(page)`; the default `IgnorePageProgress` does nothing.
    The worker's listener stores each page as `reading`, then `ok` or
    `failed`.
  - Constructor: `SheetTranscriptionService(client, session_factory)`. Each
    new AI result is committed in its own transaction right after the call.
  - Result: `SheetTranscriptionResult(pages, tokens_used, page_costs)`. The
    caller converts the pages, checks `sheet_readability_of_pages` and builds
    the score of a readable sheet with `score_from_read_pages`.
  - Code: `app/services/reading/transcription/sheet_transcription.py`.

  The worker wraps it with job state; the runner calls it directly. The runner
  creates a fresh `JobId` per sheet run only to tag log lines; no job rows are
  written.
- **Stored AI results are reused.** The runner uses the app database from the
  normal settings (migrations applied), so a second run with the same model
  and prompt costs nothing. A new prompt version or model means new calls, on
  purpose.
- Rule checks run with the same `RuleCheckSettings` as the app, from config,
  and with the stored page layouts. The note head check runs on the page images
  as in the review, unless the app has it switched off
  (`services/reading/transcription/page_note_head_check.py`). Their issues feed the
  [flag score](#flag-score).
- Pages are prepared with the worker's `page_images_from_pdf`, `find_page_layout`
  and settings, so page image hashes and layout hints, and with them stored AI
  results, match the app's. A page
  larger than the page size limit fails the sheet with `pdf_unreadable`, as in
  the worker.
- Each sheet gets its own in-memory `SheetBudget` of `sheet_token_limit`.

## Comparison level

Comparison has its own small types, because answer keys have no boxes,
confidence or element ids, and the `Score` must not get fake ones.

| Type | Fields |
|---|---|
| `ComparedEvent` | kind (note, rest or chord), pitch (notes only), length as a `Fraction`, chord pitches (the set of a chord's pitches; chords only) |
| `ComparedVoiceInMeasure` | measure index (from 0, the same in every part), events in order |
| `ComparedVoiceLine` | voice number, its voice in each measure that has one (measure indexes increasing); `events()` joins them, `events_in_measures(indexes)` picks some |
| `ComparedPart` | name, staff count, whether it is half of a split staff, voice lines (each voice number once); `events_in_measures(indexes)` gives the events voice line after voice line |
| `ComparedScore` | measure count (shared by all parts), parts in score order |

Measures are kept on the voice lines so the [part mapping](#part-mapping) can
look at the events of one system.

- `compared_score_from_score(score)` in `domain/comparison/compared_score.py`: every
  part with its name, in score order; uses the timed events, so a
  full-measure rest gets the measure's real length.
- `compared_score_from_answer_key(musicxml_bytes)` in `evaluation/answers/answer_key.py`:
  reads the MuseScore file with music21; `<rest measure="yes">` gets the
  measure's length; a part without a name gets an empty name. The staves of
  one part are one `ComparedPart`; the voices of its second staff are numbered
  3 and 4, as in the transcribed score (only the order of the file's voice
  numbers counts). Hidden rests are left out, since our export writes them for
  a staff with nothing to read. Anything else (no part, parts with different
  measure counts, a third voice on a staff, grace notes, microtones) or an
  unreadable file raises `InvalidAnswerKeyError` naming the problem; the runner
  adds the sheet name.
- Ties are ignored in v1: tied notes stay separate events, as written.

## Shared staves

Two singers on one staff can be written as one part with two voices (MuseScore,
or our joint part) or as two parts (our default split). So before comparing,
`compared_scores_per_singer` (`domain/comparison/singer_lines.py`) turns every
shared part, on both sides, into one part per singer, the upper one first,
named `<part>, voice 1` and `<part>, voice 2`.

- Only a part with two voices on one staff can be shared. It is when its name
  names two singers or most of its measures with notes hold two voices (the
  rules by which reading splits a staff).
- The decision is made once for both sides, so parts stay paired: a staff is
  also shared when the part at its place on the other side is, or when the
  reading split it into two parts (then only if the other side has fewer parts
  left and does not name a single singer). A short divisi alone, and a keyboard
  part on several staves, stay one part.
- In a measure where only one of the two voices is written, both singers get
  it.
- Marks of the staff (dynamics, words, rehearsal marks, clef changes) go to
  both singers, articulations, slurs and hairpins to the singer of their voice.

## How voice lines are compared

`compare_scores(transcribed, answer_key) -> ScoreComparison`, pure, in
`domain/comparison/score_comparison.py`. Both sides are `ComparedScore`s.

| Type | Fields |
|---|---|
| `EventCounts` | the raw counts: edit distance, answer-key events, aligned pairs, equal lengths, aligned note pairs, equal pitches; the rates as methods that return `None` for "n/a"; `sum_event_counts` pools them |
| `PartComparison` | part number (from 1, score order), transcribed part name and answer-key part name (`None` on the side without the part), `EventCounts` |
| `ScoreComparison` | `EventCounts` summed over all parts, the `PartComparison`s, measure count difference |

The runner pools the counts for the totals.

1. Parts are paired by their place in score order (part 1 with part 1, and so
   on), not by name: the AI's part names come from the sheet's labels and
   may differ from the answer key's. A part without a partner counts fully
   as insertions (only transcribed) or deletions (only in the answer key).
   Within a part pair, lines are paired by voice number; a line without a
   partner counts the same way.
2. Each pair is aligned with an edit distance (`domain/comparison/sequence_alignment.py`) (insert, delete, substitute; all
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
| `part_mapping` | systems with every part on the right staff, of all systems ([part mapping](#part-mapping)) | sums |
| `flagged_issue_count` | issues raised by the rule checks | sum |
| `corrected_bar_count` | voices of bars [pre-corrected](rule-checks.md#pre-correction) before the comparison, as in the app | sum |
| `flag_score` | the [flag score](#flag-score), for all checks, for the note head check alone and, where the sheet has part sheets, for the part sheet comparison alone | pooled counts |

In the pitch accuracy a chord counts like a note: an aligned pair of a chord
with a note or chord is a note pair, and its pitches are equal only if both
sides have the same set.

With no aligned pairs, an accuracy is reported as "n/a", not 0.

Each compared sheet also gets these rates per part (`parts`), and the totals
per part number (`totals.parts`), pooled over the compared sheets only:
failed sheets have no parts. With SATB answer keys, part 1 is the soprano on
every sheet, so the per-part totals give the accuracy per voice, as the
[v2 exit criteria](../roadmap/v2-several-parts.md#evaluation-and-exit-criteria)
ask.

## Flag score

How well the review flags fit the wrong notes, counted over the events that
were read (notes, rests and chords), after the singer split.

- An event is **wrong** unless an answer-key event is aligned with it that has
  the same kind, pitch and length. A missed answer-key event cannot be flagged
  and is not counted here (it counts in the event error rate).
- An event is **flagged** when an element issue points at it (for a chord, at
  one of its notes) or a measure issue points at its measure in its part.
  Page, part and score issues point at no note and flag none. The note head
  check, the rule checks and the part sheet comparison count; page notices such as a guessed part do not.
- Numbers: read, wrong, flagged, and wrong-and-flagged events; the share of
  wrong events that are flagged, and the share of flags that are false (on a
  right event). "n/a" without wrong or flagged events.
- A sheet folder may hold part sheets as `parts/*.pdf`, named after their part
  (`alto.pdf`). Each is read as the app reads one and matched by the app's
  suggestion (without one it is left out, and the log says so). Its issues count
  as flags, and are also counted on their own.
- Where only one voice of a shared staff is written, both singers have its
  events, so a wrong or flagged note there counts twice.
- Once for the whole review and once for the note head check alone, which is
  what its thresholds are tuned with. That check judges pitch only, so for it
  an event is wrong when kind or pitch differ, whatever the length. A second threshold pair is a second run
  with other settings; stored AI results make it free.

## Several reads

A model does not answer the same way twice. `--reads N` (1 to 10) reads the set
N times. Read 1 uses the app database; read `n` uses
`results/reads/read-<n>.db` in the evaluation folder, so each read pays its AI
calls once and a repeated run costs nothing. Each read prints its tables and
writes its own report (`-read<n>` in the name from the second on); after the
last, mean, lowest and highest of event errors, pitch and length accuracy, the
share of wrong events flagged and the share of false flags are printed
(`evaluation/reports/repeated_reads.py`). What is in the stored result's key (page
image, model and setup, prompt, schema, layout hint) is read anew in every
database when it changes; check thresholds are not part of it.

## Sheet survey

Each compared sheet is also surveyed, as in the app: one call on the first page
with staves, with the app's survey settings, a stored answer reused
(`evaluation/runs/survey_evaluation.py`). This checks assumption A15.

- From the answer key (`evaluation/answers/survey_answer_key.py`): title (else the
  movement title), composer and performers, from the score properties;
  MuseScore's placeholders count as empty. A part name that names an instrument
  (its key left aside) is that instrument; a name of singers is one voice per
  singer; else the instrument set in the file; else unknown.
- From the survey: title, composer and the performers of its staves from the
  top; the braced staves of one keyboard instrument or harp count once. A
  voice, an instrument and unknown never match each other; voice types are not
  compared.
- Numbers (`domain/comparison/survey_comparison.py`): title and composer right
  or not (not counted without one in the key; letters and digits compared,
  case ignored), performers found in order and extra ones, the calls' tokens,
  mean time, and the cost with the survey model's price. They are in the report
  and in one line under the quality table, apart from the reading's tokens.
- A failed survey is logged and left out; the sheet is still compared. Sheets
  that fail to be read are not surveyed.

## Marks

Dynamics, slurs and the other marks are counted apart from the events
(`domain/comparison/mark_comparison.py`), so a missing dot does not change the event error
rate. Parts are paired as for the events.

- A `ComparedMark` of a note also keeps its voice number, which is not
  compared.
- A `ComparedMark` has a category (dynamic, words, rehearsal, clef,
  articulation, slur, crescendo, diminuendo), its place (measure index and
  offset from the start of the measure), a value (which dynamic, clef or
  articulation, or the text; words ignore case and extra spaces) and, for slurs
  and hairpins, the place where they end. The staff is not compared.
- A mark is found when the answer key holds the same mark at the same place.
  Per category the report gives found, answer-key and extra counts, per sheet
  and in total, and the table prints one line per category.
- Answer keys are read by `evaluation/answers/answer_key_marks.py`. Notation our types
  do not know (such as staccatissimo) is ignored. The
  words "Coda" and "Segno", written exactly so, look like the signs to music21
  and are ignored too.
- A clef written just before a bar line is the next measure's clef, not a
  mark.
- Because places are counted in measures, one missed or added measure shifts
  every mark after it. Check `measure_count_difference` first.
- Failed sheets are left out of the mark counts.

## Part mapping

Whether the AI gave every staff to the right part, checked per system, in
`domain/comparison/part_mapping_comparison.py` (pure). Answer keys have no systems, so
the systems come from the transcribed score.

- `compared_systems_from_score(score)`: groups neighbouring measures of the
  first part (all parts share measure indexes) by `Provenance.page_number`
  and `system_number` into `ComparedSystem(page_number, system_number,
  measure_indexes)`. A score without system numbers makes each page
  one system.
- `compare_part_mapping(transcribed, answer_key, systems) ->
  PartMappingComparison(system_count, wrongly_mapped_systems)`. A system is
  mapped right when the transcription has as many parts as the answer key,
  and no assignment of transcribed parts to answer-key parts fits the
  system's music better than the given one (part 1 to part 1, and so on).
  The fit of an assignment is the summed edit distance of each transcribed
  part's events in the system's measures (matched by index) to its
  answer-key part's. Ties count as right, so a system where parts look alike
  (all resting) is not counted as wrong.
- Why the whole assignment and not part by part: edit distance favours short
  lines, so a quick soprano staff read almost empty would, on its own, be
  closer to a slow alto than to the soprano, and a reading error would count
  as a mapping error. As a whole, the given mapping still wins; swapped
  staves still lose. Every assignment is tried (24 for SATB); scores with
  many more parts (v7) need a faster assignment method.
- Measures matched by index: a measure the AI dropped shifts later measures
  of every part alike, so the comparison stays fair between parts.
- Report: per sheet `part_mapping` (system count, correctly mapped systems,
  the wrongly mapped ones by page and system number); in the totals the sums.
  The exit criterion "part mapping correct on every system" reads as
  `correctly_mapped_system_count == system_count`.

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
| Compared score types and `compared_score_from_score` | `domain/comparison/compared_score.py` (pure) |
| Event counts and comparison results | `domain/comparison/event_counts.py` (pure) |
| `compare_scores` | `domain/comparison/score_comparison.py` (pure) |
| One part per singer on shared staves | `domain/comparison/singer_lines.py` (pure) |
| Edit distance and alignment of any two sequences (`align_sequences`, `edit_distance_of_sequences`) | `domain/comparison/sequence_alignment.py` (pure) |
| Systems of the transcription, part mapping check | `domain/comparison/part_mapping_comparison.py` (pure) |
| Answer key reader | `evaluation/answers/answer_key.py`, the one other module allowed to import music21 (same file-level suppression; WP18 updates the notes in `backend/pyproject.toml` and `app/exporters/__init__.py`) |
| Evaluation set on disk (sheet folders, file names) | `evaluation/answers/evaluation_set.py` |
| One sheet: read, compare, count issues; `ComparedSheet`, `FailedSheet`, `SkippedSheet` | `evaluation/runs/sheet_evaluation.py` |
| Report models (Pydantic, the JSON file) | `evaluation/reports/report_models.py` |
| Totals and file name | `evaluation/reports/evaluation_report.py` |
| Printed table | `evaluation/reports/report_table.py` |
| Reading time, tokens and cost per page | `evaluation/runs/reading_cost.py` |
| Runner, command line and its setup overrides | `evaluation/command/run_evaluation.py` |
| Databases of further reads, and the summary over reads | `evaluation/reports/repeated_reads.py` |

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
  tokens, `reading`, `parts` with both part names and the rates per part, and
  `part_mapping`), `failed_sheets` (failure code, answer-key events, tokens,
  `reading`), `skipped_sheet_names` and `totals` (with `reading` over every
  read page, `system_count`, `correctly_mapped_system_count` and `parts` per
  part number). Rates are `null` for "n/a".
- The quality table gives a line per part below a sheet with several parts,
  and below the totals when any sheet has several; a line below the totals
  reads "Part mapping right on X of Y systems".
- Holds numbers only, plus the setup and tokens used per sheet. Logs name only
  sheet folders and numbers, never page images or AI output.

### Reading time and cost

`reading` is a `ReadingCostSummary` (`evaluation/runs/reading_cost.py`), built from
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
