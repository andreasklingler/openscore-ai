# Module: evaluation

[Back to overview](../README.md#principles)

How we measure how well the AI reads sheets, so prompt and model changes are
decided by numbers, not by impression. Nothing is trained: the evaluation only
runs the normal reading code on sheets whose correct transcription we know.

## The evaluation set

Lives **outside the repository** (real sheets are personal and may be under
copyright), in the folder named by the `evaluation_directory` setting
(`OPENSCORE_EVALUATION_DIRECTORY`, a field in `app/core/config.py`):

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

## Flow

```mermaid
flowchart TD
    sheet[/sheet.pdf/]
    answer[/answer.musicxml/]
    read_sheet[Page preparation, then<br/>transcribe_sheet_pages, assembly]
    lines_t[voice_lines_from_score]
    lines_a[voice_lines_from_answer_key]
    compare[compare_voice_lines]
    report[/Report: numbers per sheet<br/>and in total/]

    sheet --> read_sheet --> lines_t --> compare
    answer --> lines_a --> compare
    compare --> report
```

- **Same reading code as the app.** WP17 provides a job-independent service
  function, `transcribe_sheet_pages`, that takes page images and settings and
  returns a `TranscribedPage` or `FailedPage` per page plus the tokens used.
  The worker wraps it with job state; the runner calls it directly. The runner
  creates a fresh `JobId` per sheet run only to tag log lines; no job rows are
  written.
- **Stored AI results are reused.** The runner uses the app database from the
  normal settings (migrations applied), so a second run with the same model
  and prompt costs nothing. A new prompt version or model means new calls, on
  purpose.
- Rule checks run with the same `RuleCheckSettings` as the app, from config.

## Comparison level

Comparison has its own small types, because answer keys have no boxes,
confidence or element ids, and the `Score` must not get fake ones.

| Type | Fields |
|---|---|
| `ComparedEvent` | kind (note or rest), pitch (notes only), length as a `Fraction` |
| `ComparedVoiceLine` | staff number, voice number, events in order |

- `voice_lines_from_score(score)` in `domain/score_comparison.py`: uses the
  timed events, so a full-measure rest gets the measure's real length.
- `voice_lines_from_answer_key(musicxml_bytes)` in `evaluation/answer_key.py`:
  reads the MuseScore file with music21; `<rest measure="yes">` gets the
  measure's length.
- Ties are ignored in v1: tied notes stay separate events, as written.

## How voice lines are compared

`compare_voice_lines(transcribed, answer_key) -> ScoreComparison`, pure, in
`domain/score_comparison.py`.

1. Lines are paired by (staff number, voice number). A line without a partner
   counts fully as insertions or deletions.
2. Each pair is aligned with an edit distance (insert, delete, substitute; all
   cost 1). Two events are equal when kind, pitch and length match. Among
   alignments of equal cost, prefer substitution, then deletion, then
   insertion, so results are repeatable.
3. Aligned pairs are the matched and substituted pairs.

| Measure | Per sheet | Total |
|---|---|---|
| `event_error_rate` | edit distance / answer-key events (0 is perfect) | total edit distance / total answer-key events |
| `pitch_accuracy` | equal pitches / aligned note pairs | pooled over all aligned note pairs |
| `length_accuracy` | equal lengths / aligned pairs | pooled over all aligned pairs |
| `measure_count_difference` | transcribed minus answer-key measures | sum of absolute differences |
| `flagged_issue_count` | issues raised by the rule checks | sum |

With no aligned pairs, an accuracy is reported as "n/a", not 0.

**Failed sheets** (all pages failed, no music found, budget exceeded) count
as `event_error_rate = 1.0` with no other measures, and the report lists their
reason code, so totals stay comparable between runs. Pages that failed inside
an otherwise readable sheet are simply missing, so their events count as
deletions.

## Parts and where they live

| Part | Where |
|---|---|
| Comparison types, `voice_lines_from_score`, `compare_voice_lines` | `domain/score_comparison.py` (pure) |
| Answer key reader | `evaluation/answer_key.py`, the one other module allowed to import music21 (same file-level suppression; WP18 updates the notes in `backend/pyproject.toml` and `app/exporters/__init__.py`) |
| Runner and report | `evaluation/run_evaluation.py`, command line |

`evaluation/` is a top-level layer next to `services/`: it may use `services`,
`llm`, `storage` and `domain`, and nothing imports it.

## Report

- Printed as a table and written to
  `results/<date>T<time>-<model>-<prompt version>.json` in the evaluation
  folder, with `/`, `:` and spaces in names replaced by `-`. Never written into
  the repository.
- Holds numbers only, plus model, prompt version, schema version and tokens
  used per sheet. Logs name only sheet folders and numbers, never page images
  or AI output.

## Tests

- Unit tests use small hand-written MusicXML and synthetic scores, never real
  sheets.

## When to run it

- Before merging any change to the prompt, the output schema or the model
  setting. The PR description quotes the total numbers, old vs new.
- Not in CI: it needs the real sheets and costs money on new prompts.
