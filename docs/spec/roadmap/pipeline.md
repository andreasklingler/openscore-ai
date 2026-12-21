# Target pipeline and checkpoints

[Back to roadmap](README.md)

The v1 pipeline reads a page in one AI call and checks the result at the end.
A full-score page is too dense for that to be enough: an error in an early
step (a staff given to the wrong part) spoils everything after it. So the
target pipeline puts a **checkpoint** after every step.

## Stages

```mermaid
flowchart TD
    prepare[1. Page preparation]
    layout[2. Layout<br/>systems, staves, bar lines]
    read[3. Reading<br/>music per system]
    assemble[4. Assembly<br/>pages into one score]
    sources[5. Second sources<br/>part sheets]
    review_layers[6. Review layers<br/>rules, then AI]
    human[7. Human review]
    export[8. Export]

    prepare --> layout --> read --> assemble --> sources --> review_layers --> human --> export
```

An optional [sheet survey](sheet-survey.md) (metadata, parts, optional user
confirmation) runs after the staves are found and before reading. New compared with v1: the layout stage (v2), second sources (v5) and AI
review layers (v6). Reading moves from whole pages to systems when the
[assumption A1](assumptions.md) that whole pages are good
enough fails.

## A checkpoint

Every stage ends the same way.

```mermaid
flowchart LR
    result[/Stage result/]
    checks[Checkpoint<br/>deterministic checks]
    next[Next stage]
    reread[Re-read the failing region<br/>closer or stronger]
    issue[/Review issue/]

    result --> checks
    checks -- "passes" --> next
    checks -- "fails, budget left" --> reread --> checks
    checks -- "fails, no budget<br/>or re-read did not help" --> issue --> next
```

- Checks are pure functions, like the v1 rule checks: free, fast, tested.
- A re-read is bounded: at most one per region and step of the
  [escalation ladder](#escalation-ladder), and always within the sheet's
  token budget.
- A failure that is not fixed by a re-read becomes a `ReviewIssue` that points
  at the region, so the human sees why the place is doubtful. This needs two
  additive changes to the [review types](../modules/rule-checks.md#issues-and-fixes):
  an `IssueLevel.system` member and an optional `region` box on
  `ReviewIssue`, which `review_issue_response_from_issue` uses for the
  highlight when it is set.
- Issues are not stored ([review](../modules/review.md)): they are rebuilt on
  every check run. So each new source of issues (stored checkpoint results,
  part-sheet comparisons) is a `ReviewLayer` whose constructor takes the
  stored results; it builds its issues from them plus the current score, with
  stable `IssueId`s, and drops those a decision has resolved.
- Every checkpoint result is stored with the job, so the review screen and the
  evaluation report can show which checks fired and how often a re-read helped.

## Checks per checkpoint

| After | Check | Finds | Version |
|---|---|---|---|
| Preparation | resolution, blur and tilt within limits | a page too poor to read, before any paid call | v6 |
| Layout | every system has the expected staff groups; staves in a system have the same number of bar lines | a missed or invented staff or bar line | v2 |
| Layout | every staff is assigned to exactly one part; part order is the same in every system | wrong part mapping | v2 |
| Layout | clef and key signature at a system start match the part's previous ones | a staff given to the wrong part | v2, v3 |
| Reading | each staff has as many measures as the layout's `measure_count` for it (bar lines found, see the [layout module](../modules/layout.md#how-bar-lines-are-found); only meaningful where the bar lines were found by image analysis, not given to the AI in the prompt) | measures merged or split by the AI | v2 |
| Reading | each voice fills its measure (v1 check, per voice) | rhythm errors | v1 |
| Reading | notes that sound at the same time in different staves sit at about the same horizontal position on the page | a wrong duration earlier in the measure | v2 |
| Reading | key signatures agree across parts (after transposition, from v7) | a misread key or a wrong instrument transposition | v2, v7 |
| Reading | time signatures agree across parts | a missed or misread time signature, which also makes parts drift apart in MIDI | v2 |
| Assembly | every part has the same number of measures; rehearsal marks and printed numbers run in order | a lost or doubled measure, a lost page | v2, v4 |
| Assembly | ties, slurs and hairpins that cross a system or page break have both ends | broken spanners | v4 |
| Assembly | every sung note in a texted part has a syllable or a continuation | misaligned lyrics | v4 |
| Second sources | each part sheet agrees with its part in the score | any reading error in either source | v5 |
| Review layers | notes stay in the range of their voice or instrument (extends `check_extreme_pitch`); harmony at each beat is plausible | wrong pitches | v2 (voice range), v6 (harmony), v7 (instrument range) |

The horizontal-position check deserves a note: on a full score, everything
that sounds together is written above each other. Our model knows the time of
every note (from durations) and its position on the image (from its box).
When two staves disagree on which notes line up, one of them has a wrong
duration. This check is free and catches the most common rhythm error
across parts. Whether boxes are precise enough is
[assumption A4](assumptions.md).

## Escalation ladder

A region (a system, a staff group or a measure) that fails a checkpoint climbs
one step at a time, and stops at the first step that passes.

```mermaid
flowchart LR
    page[Whole page<br/>main model]
    system[System crop<br/>main model]
    staff_group[Staff group crop<br/>main model]
    strong[Same crop<br/>stronger model]
    human[Human review]

    page --> system --> staff_group --> strong --> human
```

- The first step is the v1 behaviour. Most pages should stop there, which
  keeps cost close to v1.
- Crops keep their offset on the page, so boxes from a crop map back to page
  positions and the review still highlights the right spot.
- **Which reading wins.** The reading of the last step taken goes into the
  `Score`, because it was read closer up or by a stronger model.
- **Disagreement is a signal.** Where two readings of the same region differ,
  the earlier reading goes into the element's `Provenance` alternative
  readings and its confidence is lowered. The existing low-confidence check
  then raises the issue with that reading as its fix, on every re-run of the
  checks, with no new issue path.
- **Double reading** (optional, [A8](assumptions.md)) reads a region twice on
  purpose, with the same model on two crop sizes, only to get that signal.
- Every step is a stored AI result under its own cache key (the crop has its
  own image hash), so a retried job never pays twice.

## New model levels

Following "data models first", each new abstraction level gets its own types
and named, tested conversions. Names are proposals.

| Level | Model | Kind |
|---|---|---|
| Page layout from the AI or image analysis | `PageLayoutOutput` | Pydantic (boundary) |
| Page layout | `PageLayout` with `SystemLayout`, `StaffLayout`, `BarLinePosition` | dataclass |
| Which staff is which part | `StaffAssignment` (page, system, staff, `voices`: one or more entries of part id and staff number in the part, from v3 also stem direction; one entry in v2, two on a shared staff in v3), collected in `PartAssignment` with the parts and the pages whose staff counts differ | dataclass |
| Image region to read | `ReadingRegion` (page, box, staves, escalation step) | dataclass |
| Checkpoint result | `CheckpointResult` (checkpoint, region, passed checks, failures) | dataclass |
| Second source | `SourceDocument` (source number, 1 for the main source; kind: main or part sheet; part id for a part sheet) | dataclass |
| Source comparison | `SourceDisagreement` | dataclass |

Conversions (proposed): `page_layout_from_output`,
`staff_assignments_from_pages`, `reading_regions_from_layout`,
`multi_staff_page_from_ai_output`, `assemble_score_from_multi_staff_pages`,
`source_disagreements_from_scores`.
