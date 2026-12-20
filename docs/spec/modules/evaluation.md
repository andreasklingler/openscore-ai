# Module: evaluation

[Back to overview](../README.md#principles)

How we measure how well the AI reads sheets, so prompt and model changes are
decided by numbers, not by impression. Nothing is trained: the evaluation only
runs the normal pipeline on sheets whose correct transcription we know.

## The evaluation set

Lives **outside the repository** (real sheets are personal and may be under
copyright), in the folder named by `OPENSCORE_EVALUATION_DIRECTORY`:

```
evaluation/
├── <sheet-name>/
│   ├── sheet.pdf          the scan, as a user would upload it
│   └── answer.musicxml    the correct transcription, made by hand in MuseScore
└── results/               written by the evaluation run
```

- One part, one voice per answer key in v1, like the rest of v1.
- Start small: 3 to 10 sheets, a few pages each, mixing clean and messy ones.

## Flow

```mermaid
flowchart TD
    sheet[/sheet.pdf/]
    answer[/answer.musicxml/]
    pipeline[Page preparation,<br/>transcription, assembly]
    read_key[score_from_answer_key]
    compare[compare_scores]
    report[/Report: numbers per sheet<br/>and in total/]

    sheet --> pipeline --> compare
    answer --> read_key --> compare
    compare --> report
```

- The run uses the same code as the app (page preparation, transcription
  stage, assembly) but no web server, worker or job tables.
- Stored AI results are reused as usual, so running the set again with the
  same model and prompt costs nothing. A new prompt version or model means new
  calls, on purpose.

## Parts and where they live

| Part | Where | Job |
|---|---|---|
| Answer key reader | `evaluation/answer_key.py` | `score_from_answer_key(musicxml_bytes) -> Score` with music21; the second module allowed to import music21, with the same documented suppression |
| Comparison | `domain/score_comparison.py` | `compare_scores(transcribed, answer_key) -> ScoreComparison`, pure |
| Runner | `evaluation/run_evaluation.py` | command line: runs every sheet, writes the report |

`evaluation/` is a new top-level layer next to `services/`: it may use
`services`, `llm`, `storage` and `domain`, and nothing imports it.

## How scores are compared

Element ids, boxes and confidence are ignored; only the music counts.

1. Each voice line becomes a sequence of events: note (pitch, duration) or
   rest (duration). A full-measure rest counts as one event.
2. The two sequences are aligned with an edit distance (insert, delete,
   substitute), where two events are equal when kind, pitch and duration
   match.
3. From the alignment:

| Measure | Meaning |
|---|---|
| `event_error_rate` | edit distance / number of answer-key events (0 is perfect; comparable to the benchmarks' normalized edit distance) |
| `pitch_accuracy` | share of aligned note pairs with the same pitch |
| `duration_accuracy` | share of aligned event pairs with the same duration |
| `measure_count_difference` | transcribed minus answer-key measures |
| `flagged_issue_count` | how many issues the rule checks raise on the transcription |

Totals are weighted by the number of answer-key events.

## Report

- Printed as a table and written to `results/<date>-<model>-<prompt version>.json`
  in the evaluation folder, never into the repository.
- Holds numbers only, plus model, prompt version, schema version and tokens
  used per sheet.

## When to run it

- Before merging any change to the prompt, the output schema or the model
  setting. The PR description quotes the total numbers, old vs new.
- Not in CI: it needs the real sheets and costs money on new prompts.
