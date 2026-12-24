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

- **Upload.** A job holds one full score and any number of
  [part sheets](../modules/jobs-and-storage.md#part-sheets), each a
  `PartSheet`. The user picks the part it belongs to from the parts found in
  the score.
- **Reading.** A part sheet is a single-part sheet, so the v1 pipeline (plus
  v4 features) reads it.
- **Alignment.** Parts differ in layout: multi-measure rests, cue notes, other
  line breaks. Alignment expands multi-measure rests and uses rehearsal marks
  and printed measure numbers as anchors ([A9](assumptions.md)). Cue notes
  (small notes of another part) are to be left out of the comparison; the score
  model does not mark them yet, so for now they show as differences.
- **Comparison.** A new function, `source_disagreements_from_scores`. It can
  reuse the edit-distance alignment of the
  [evaluation comparison](../modules/evaluation.md#comparison-level), but not
  `compare_scores` itself, which only returns counts and has no element ids.
  The new function keeps the element ids of both sides, so each difference
  becomes a `SourceDisagreement` pointing at a score element.

## Review

- A disagreement is a review issue on the score element, raised by a
  `PartSheetComparisonLayer` built from the stored comparison (see
  [pipeline](pipeline.md#a-checkpoint)). Its `SuggestedFix` is the part's
  reading; keeping the score's reading is the existing `DecisionKind.keep`.
  Differences by an extra or missing event use the `ScoreEdit` members
  `InsertEvent` and `RemoveEvent`. The review shows both page images, score and part,
  side by side at that measure.
- Not built yet: agreement raises confidence: an element both sources read the same way
  with high confidence needs no review, even if one reading alone was
  doubtful. This can cut review work, not only add issues.
- The result is always the full score. Part sheets only serve as a check.

## Words

Decided by Andreas (2026-12-23): if the score has no readable words for a
voice, the app takes them from the part sheet; if both have words and they
differ, the user decides in the review. Notes are only taken over without
asking when the AI, seeing both pictures, is sure
(decided by Andreas on 2026-12-24, see [AI solving](../modules/ai-solving.md#part-sheets)).

- Built bar by bar: a bar of the compared voice without a single syllable takes
  the sheet's words. They are added when the score is shown or exported, so
  removing the sheet removes them again.
- A difference is one issue per bar (`part_sheet_words`), ignoring punctuation,
  capitals and hyphens. Only the verses the sheet has are compared and changed.
  Its fix is a `SetLyrics` edit per note; there is none when a syllable of the
  sheet has no note in the score to go on.
- With two sheets for one part, the first one fills an empty bar.

## Known limits

- The comparison is computed again on every review from the stored sheet scores; it is not
  stored.
- A fix that would make a voice longer than its bar is not offered until the bar has room.
- Cue notes are not told apart from the part's own notes, so they show as differences.
- Only one voice of a sheet is compared: the second voice of a divisi bar is not checked.
- "Agreement raises confidence" (see [review](#review)) is not built: a sheet only adds issues.
- Only sheets the user matched to a part are compared. A difference in a chord and a missing
  or extra bar come without a suggested fix.

## Model changes

- `PartSheet` (source number from 2, file, state, matched part id) and a
  source number in `Provenance` (which PDF the page belongs to; 1, the full
  score, by default).
- Element ids of part-sheet elements get a source prefix (`S2-P1-pg3-m2`), so
  they never collide with the score's ids for the same page number.
- `SourceDisagreement` (score element, part sheet element, kind of
  difference).
- The full score stays in `jobs` and `pages` as source 1; only part sheets
  get tables of their own, so existing jobs don't change.

## Evaluation and exit criteria

- Answer keys: one choir piece with its score and two part sheets.
- Exit (proposal): alignment succeeds for every part sheet in the set; at
  least half of the remaining reading errors in the score are found as
  disagreements.
- Assumptions tested: A9, A14.

## Open

- Known limit: where both sources are misread the same way, comparison
  can't see it; only the other checks can.
- Whether the export may also produce the part sheets as separate MusicXML
  files (easy with music21), as a by-product.
