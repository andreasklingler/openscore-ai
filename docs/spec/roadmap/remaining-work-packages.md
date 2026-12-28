# Remaining work packages

[Back to roadmap](README.md) · Earlier packages: [v2](v2-work-packages.md), [v3](v3-work-packages.md)

Everything still to build, in the order Andreas approved (2026-12-22):
"please implement everything". Same process as before: one package = one
feature = one PR, under about 400 changed lines with tests, reviewed by the
code-reviewer agent, and each package updates the module spec it changes.
This page replaces the order of the version pages; those still describe what
each feature is.

```mermaid
flowchart TD
    s1[Step 1: dynamics, slurs and other marks<br/>15 PRs]
    s2[Step 2: piano, organ and similar<br/>5 PRs]
    s3[Step 3: better and cheaper reading<br/>14 PRs]
    s4[Step 4: part sheets as a double check<br/>9 PRs]
    s5[Step 5: phone photos<br/>5 PRs]
    s6[Step 6: orchestra and transposition<br/>8 PRs]

    s1 --> s2 --> s3 --> s4 --> s5 --> s6
```

56 PRs in total. The count for later steps is an estimate: each step starts
with a trial on a real page, which can add, merge or drop packages. Andreas
moved the marks before piano and organ (2026-12-22).

**The simplifications** named below are the six refactorings Andreas chose on
2026-12-22 (one PR each, not counted here): 1 one retry loop, 2 part ids only
in assembly, 3 one path from read pages to the score, 4 the survey as an
unconfirmed choice, 5 version-history names, 6 typed id parsing.

**Lyrics** are read by their own packages ([below](#lyrics)).

## Rules for every step

- A package marked **run** changes a prompt, output schema or model setting,
  so it needs an old-vs-new [evaluation run](../modules/evaluation.md#when-to-run-it)
  before it merges. Andreas runs it, against answer keys he has corrected.
- Each step needs its own answer keys before its **run** packages: step 1 a
  page with dynamics and slurs, step 2 a choir page with organ, step 4 a score
  with its part sheets, step 6 a page with transposing instruments.

## Step 1: dynamics, slurs and other marks

[v4](v4-text-and-expression.md) without lyrics. Nothing here needs a piano or
organ package. 93 can start now; 94 after it; 95 also waits for
simplifications 2 and 3, which change the same code.

| # | Package | Needs |
|---|---|---|
| 93 | **Model for marks**: `Measure.directions` (dynamics, words, rehearsal marks, clef changes), `Note.articulations`, `Part.spanners` (slurs, hairpins); stored format stays 2 (new default-empty fields) | none |
| 94 | **Output and prompt for marks**, not live | 93 |
| 95 | **Marks into the score**: conversion and assembly, spanners across systems and pages | 94, simplifications 2 and 3 |
| 96 | **Marks in the export**: MusicXML, PDF, and dynamics as MIDI velocities | 93 |
| 97 | **Checks for marks**: spanners with both ends, rehearsal marks in order; shown in the review | 95 |
| 98 | **Evaluation of marks** | 93 |
| 99 | **Switch marks on** (**run**): a setting, off by default; marks are read in a second call | 95 to 98 |
| 100 | **Tuplets in the model and export** | 99 |
| 123 | **Reading tuplets** (**run**) | 100 |
| 101 | **Repeats and endings in the model and export**; MIDI plays them out | 99 |
| 124 | **Reading repeats and endings** (**run**) | 101 |
| 126 | **Double and final bar lines** in the model and export | 101 |
| 127 | **Fermata on a rest** in the model and export | 93 |
| 128 | **D.C., D.S., Fine, segno and coda** in the model and export; MIDI plays the jumps, a check flags a jump without a target | 101 |
| 129 | **Reading them** (**run**) | 126 to 128 |

## Step 2: piano, organ and other instruments on several staves

This covers every instrument that one player reads from several staves: piano
and organ, and also harp, harpsichord, harmonium, celesta or accordion
(Andreas, 2026-12-22). Already built: brace detection, keyboard parts from
printed labels, two voices and chords, export of multi-staff parts, and
**joint S/A** (the confirm screen can keep two singers in one part). What is
left:

| # | Package | Needs |
|---|---|---|
| 61 | **Several staves, one part, on the confirm screen**: the survey's instrument, brace and organ pedal answers pre-fill a group; the user can join or separate staves for any instrument; the choice reaches assembly | simplifications 2 to 4 |
| 73 | **Evaluation with voices** (as in [v3](v3-work-packages.md)): answer keys with two voices per staff, chords and keyboard parts | none |
| 74 | **Review names part and voice** ("Alto, bar 12"), as in v3 | simplification 6 |
| 83 | **Checks for multi-staff parts**: no ledger-line false alarms on instruments (they already get no voice range check); duration and tie checks tested on a grand staff | 73 |
| 84 | **Reading multi-staff instruments** (**run**): prompt fixes from a trial read of a real organ page, including slurs and dynamics between the staves; harmonium, celesta and accordion added to the instrument list | 61, 73 |

Simplifications 2 to 4 change the path from the AI's answer to the score, so
61 starts after them, and 74 after simplification 6. 73 needs neither.

## Step 3: better and cheaper reading

Goal: fewer wrong notes, flags that are worth looking at, and clearly less
time and cost per page (today about 20 cents and 4 minutes for a two-system
choir page). Andreas's long-term target is under 5 US cents per page
(2026-12-22); it is a target, not a promise.

| # | Package | Needs |
|---|---|---|
| 59 | **Survey in the evaluation** (as in [v2](v2-work-packages.md), assumption A15) | none |
| 85 | **Flag score in the evaluation**: how many wrong notes are flagged, and how many flags are false; several reads per setup | 73 |
| 86 | **Corrected bars are marked** in the review's rendered score and in the PDF export | none |
| 87 | **Two voices with different rhythms** (**run**), for example a quarter against two eighths on a shared note head | 73 |
| 88 | **Notes on ledger lines** (**run**): a short trial picks between reporting the staff position and reading a zoomed crop | 73 |
| 89 | **Fewer false alarms** from the note head check, tuned with the flag score | 85 |
| 38 | **System issues** (as in v2): not built. The mismatch issue exists as `guessed_part`, and the checks of package 48 point at measures, so no system level or region box is needed yet | none |
| 48 | **Cross-part checks** (as in v2, for the parts as v3 assigns them): built as bar count against the layout, and time and key agreement across parts. Not built: flags for disagreeing bar lines between staves (those systems are not checked) and clef or key changes at system starts inside a page (the page break check covers pages only) | none |
| 39 | **Alignment check** (as in v2) | none |
| 77 | **Crossing voices check** (as in v3) | none |
| 41 | **Review API with parts** (as in v2) | 74 |
| 49 | **Review screen with parts** (as in v2): filter by part | 41 |
| 90 | **Shorter AI answer** (**run**): a compact output schema, the main cost | 85 |
| 91 | **Cheap read first, then zoom** (**run**): only doubtful systems are read again, closer up or with a stronger setting | 85, 90 |
| 92 | **Cheaper default model and effort** (**run**), chosen from benchmark runs | 90, 91 |

## Step 4: part sheets as a double check

[v5](v5-part-sheets.md).

| # | Package | Needs |
|---|---|---|
| 102 | **Several PDFs per job**: `PartSheet`, source in provenance and ids, migration | none |
| 125 | **Upload part sheets**: upload API and screen for further PDFs | 102 |
| 103 | **Read a part sheet** with the existing pipeline | 102 |
| 104 | **Match sheet to part**: a suggestion from the pitch sequence and the instrument or voice name; the user confirms it | 103, 125 |
| 105 | **Align and compare** part sheet and score bar by bar, anchored on rehearsal marks (`source_disagreements_from_scores`) | 95, 104 |
| 106 | **Insert and remove edits**, so a missing or extra note can be fixed | none |
| 107 | **Disagreements as review issues** | 104 to 106 |
| 108 | **Review with both pages** side by side | 107 |
| 109 | **Evaluation with part sheets** | 107 |

## Step 5: phone photos

The photo part of [v6](v6-photos-and-ai-review.md). First a free trial checks
whether a phone scanner app is already good enough (assumption A10); if it is,
the advice is documented and none of 110 to 114 is built.

| # | Package | Needs |
|---|---|---|
| 110 | **Photo upload** (JPG, PNG) | none |
| 111 | **Find and cut out the page** | 110 |
| 112 | **Flatten curved pages** from their staff lines | 111 |
| 113 | **Even out light** | 110 |
| 114 | **Photo quality check** before any paid call | 110 |

## Step 6: orchestra and transposition

[v7](v7-instruments.md).

| # | Package | Needs |
|---|---|---|
| 115 | **Transposing parts**: `Part.transposition`, `concert_pitch`, correct MIDI and MusicXML | none |
| 116 | **Transposition from the sheet** (**run**): survey reads "in B", "in F"; shown and corrected on the confirm screen | 59, 115 |
| 117 | **Many staves per system**: instrument groups, braces and brackets on large pages | none |
| 118 | **Instrument pairs on one staff**, joint by default | 117 |
| 119 | **Large pages** (**run**): read system by system so the answer isn't cut off | 117, 91 |
| 120 | **Reading with instruments** (**run**): staff instruments and transposition in the prompt | 116, 117 |
| 121 | **Instrument checks**: keys agree after transposition, notes in range | 115 |
| 122 | **Evaluation with instruments** | 115 |

## Lyrics

Added by Andreas on 2026-12-23, to be built before the next hard test.

| # | Package | Needs |
|---|---|---|
| 130 | **Lyrics in the model and export**: `Note.lyrics`, storage, MusicXML and PDF | none |
| 131 | **Reading lyrics** (**run**): a third AI call per page with the notes already read and the confirmed lyrics language, behind a setting that is off by default | 130 |
| 132 | **Words compared with part sheets**: a difference is a review issue, like a note difference | 131 |

## Harmony check and AI solving

Added by Andreas on 2026-12-23: the review of a piece like his Introitus should
have at most 3 to 5 cases. He dropped the fixed limit on 2026-12-24.

| # | Package | Needs |
|---|---|---|
| 133 | **Harmony check** ([spec](../modules/harmony-check.md)): find doubtful notes without any AI call | none |
| 134 | **AI solving** (**run**): the AI gets each doubtful bar with all parts and its picture, and settles what it can | 133 |
| 135 | **At most five cases**: what the AI settled is listed and can be undone, the most important doubts stay | 134 |

## Not planned

The other AI review layers of v6; reading presets and the extra credit fields
of the [sheet survey](sheet-survey.md); the layout-fix review and double
reading.
