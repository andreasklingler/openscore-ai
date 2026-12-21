# v5: part sheets as a second source

[Back to roadmap](README.md) · Previous: [v4 text and expression](v4-text-and-expression.md) · Next: [v6 photos and AI review](v6-photos-and-ai-review.md)

## Goal

Andreas can sometimes give the separate part sheets (one singer's or one
instrument's music) next to the full score. The same music, written a second
time, is the best double check there is: where score and part disagree, at
least one of them is misread or miswritten.

## Flow

```mermaid
flowchart TD
    score_pdf[/Full score PDF/]
    part_pdfs[/Part sheet PDFs<br/>optional/]
    read_score[Read the score<br/>v2 to v4 pipeline]
    read_parts[Read each part sheet<br/>v1 pipeline, one part]
    align[Align part with<br/>its part in the score]
    compare[Compare measure by measure]
    issues[/Review issues<br/>with both readings/]

    score_pdf --> read_score --> align
    part_pdfs --> read_parts --> align
    align --> compare --> issues
```

- **Upload.** A job holds one full score and any number of part sheets, each
  a `SourceDocument` with its kind and the part it belongs to. The user picks
  the part from the parts found in the score.
- **Reading.** A part sheet is a single-part sheet, so the v1 pipeline (plus
  v4 features) reads it.
- **Alignment.** Parts differ in layout: multi-measure rests, cue notes, other
  line breaks. Alignment expands multi-measure rests and uses rehearsal marks
  and printed measure numbers as anchors ([A9](assumptions.md)). Cue notes
  (small notes of another part) are left out of the comparison.
- **Comparison.** Reuses the evaluation comparison (`compare_scores` from
  [WP18](../modules/evaluation.md#comparison-level)), which already compares
  two readings voice line by voice line. Each difference becomes a
  `SourceDisagreement`.

## Review

- A disagreement is a review issue on the score element, with two suggested
  fixes: "take the score's reading" and "take the part's reading". The review
  shows both page images, score and part, side by side at that measure.
- Agreement raises confidence: an element both sources read the same way
  with high confidence needs no review, even if one reading alone was
  doubtful. This can cut review work, not only add issues.
- The result is always the full score. Part sheets only serve as a check.

## Model changes

- `SourceDocument` (kind: full score or part sheet, part id) and per-source
  page numbers in `Provenance` (which source the page belongs to).
- `SourceDisagreement` (score element, part sheet element, kind of
  difference).
- Jobs and the database get a source per uploaded PDF; existing jobs have one
  source of kind full score.

## Evaluation and exit criteria

- Answer keys: one choir piece with its score and two part sheets.
- Exit (proposal): alignment succeeds for every part sheet in the set; at
  least half of the remaining reading errors in the score are found as
  disagreements.
- Assumptions tested: A8 (disagreement points at real errors), A9.

## Open

- Should a disagreement where both sources read the same wrong thing be
  possible to spot at all? Not by comparison; only by the other checks.
- Whether the export may also produce the part sheets as separate MusicXML
  files (easy with music21), as a by-product.
