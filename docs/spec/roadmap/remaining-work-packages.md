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
    s1[Step 1: piano and organ<br/>5 PRs]
    s2[Step 2: better and cheaper reading<br/>14 PRs]
    s3[Step 3: dynamics, slurs and other marks<br/>9 PRs]
    s4[Step 4: part sheets as a double check<br/>8 PRs]
    s5[Step 5: phone photos<br/>5 PRs]
    s6[Step 6: orchestra and transposition<br/>8 PRs]

    s1 --> s2 --> s3 --> s4 --> s5 --> s6
```

49 PRs in total. The count for later steps is an estimate: each step starts
with a trial on a real page, which can add, merge or drop packages.

**Lyrics are postponed** (Andreas, 2026-12-22: probably too hard to read).
No package below reads them.

## Rules for every step

- A package marked **run** changes a prompt, output schema or model setting,
  so it needs an old-vs-new [evaluation run](../modules/evaluation.md#when-to-run-it)
  before it merges. Andreas runs it, against answer keys he has corrected.
- Each step needs its own answer keys before its **run** packages: step 1 a
  choir page with organ, step 3 a page with dynamics and slurs, step 4 a score
  with its part sheets, step 6 a page with transposing instruments.

## Step 1: piano and organ

Already built: brace detection, keyboard parts from printed labels, two voices
and chords, export of multi-staff parts, and **joint S/A** (the confirm screen
can keep two singers in one part). What is left:

| # | Package | Needs |
|---|---|---|
| 61 | **Keyboard parts on the confirm screen**: the survey's instrument and organ pedal answers pre-fill a keyboard group; the user can join or separate staves; the choice reaches assembly | simplifications 2 to 4 |
| 73 | **Evaluation with voices** (as in [v3](v3-work-packages.md)): answer keys with two voices per staff, chords and keyboard parts | none |
| 74 | **Review names part and voice** ("Alto, bar 12"), with the right staff highlighted in a multi-staff part | simplification 6 |
| 83 | **Checks for keyboard parts**: no choir range or ledger-line false alarms on instruments; duration and tie checks tested on a grand staff | 73 |
| 84 | **Keyboard reading** (**run**): fixes to the prompt from a trial read of a real organ page | 61, 73 |

The simplifications in progress change the path from the AI's answer to the
score. 61 and 74 start after them; 73 can start now.

## Step 2: better and cheaper reading

Goal: fewer wrong notes, flags that are worth looking at, and under 5 US
cents and clearly less time per page (today about 20 cents and 4 minutes for
a two-system choir page). The cost is a target, not a promise.

| # | Package | Needs |
|---|---|---|
| 85 | **Flag score in the evaluation**: how many wrong notes are flagged, and how many flags are false; several reads per setup | 73 |
| 86 | **Corrected bars are marked** in the review's rendered score and in the PDF export | none |
| 87 | **Two voices with different rhythms** (**run**), for example a quarter against two eighths on a shared note head | 73 |
| 88 | **Notes on ledger lines** (**run**): a short trial picks between reporting the staff position and reading a zoomed crop | 73 |
| 89 | **Fewer false alarms** from the note head check, tuned with the flag score | 85 |
| 38 | **System issues** (as in [v2](v2-work-packages.md)) | none |
| 48 | **Cross-part checks** (as in v2) | 38 |
| 39 | **Alignment check** (as in v2) | 38 |
| 77 | **Crossing voices check** (as in v3) | none |
| 41 | **Review API with parts** (as in v2) | 38, 74 |
| 49 | **Review screen with parts** (as in v2): filter by part, region highlight | 41 |
| 90 | **Shorter AI answer** (**run**): a compact output schema, the main cost | 85 |
| 91 | **Cheap read first, then zoom** (**run**): only doubtful systems are read again, closer up or with a stronger setting | 85, 90 |
| 92 | **Cheaper default model and effort** (**run**), chosen from benchmark runs | 90, 91 |

## Step 3: dynamics, slurs and other marks

[v4](v4-text-and-expression.md) without lyrics.

| # | Package | Needs |
|---|---|---|
| 93 | **Model for marks**: `Measure.directions` (dynamics, words, rehearsal marks, clef changes), `Note.articulations`, `Part.spanners` (slurs, hairpins); stored format raised | none |
| 94 | **Output and prompt for marks**, not live | 93 |
| 95 | **Marks into the score**: conversion and assembly, spanners across systems and pages | 94 |
| 96 | **Marks in the export**: MusicXML, PDF, and dynamics as MIDI velocities | 93 |
| 97 | **Checks for marks**: spanners with both ends, rehearsal marks in order; shown in the review | 95 |
| 98 | **Evaluation of marks** | 93 |
| 99 | **Switch marks on** (**run**) | 95 to 98 |
| 100 | **Tuplets** (**run**): model, reading and export | 99 |
| 101 | **Repeats and endings** (**run**): model, reading, export; MIDI plays them out | 99 |

## Step 4: part sheets as a double check

[v5](v5-part-sheets.md).

| # | Package | Needs |
|---|---|---|
| 102 | **Several PDFs per job**: `SourceDocument`, source in provenance and ids, migration | none |
| 103 | **Read a part sheet** with the existing pipeline | 102 |
| 104 | **Match sheet to part**: a suggestion from instrument name, key, rests and first notes; the user confirms on upload | 103 |
| 105 | **Align and compare** part sheet and score bar by bar (`source_disagreements_from_scores`) | 103 |
| 106 | **Insert and remove edits**, so a missing or extra note can be fixed | none |
| 107 | **Disagreements as review issues** | 104 to 106 |
| 108 | **Review with both pages** side by side | 107 |
| 109 | **Evaluation with part sheets** | 107 |

## Step 5: phone photos

The photo part of [v6](v6-photos-and-ai-review.md). Before 111 and 112, a free
trial checks whether a phone scanner app is already good enough (assumption
A10); if it is, they are dropped.

| # | Package | Needs |
|---|---|---|
| 110 | **Photo upload** (JPG, PNG) | none |
| 111 | **Find and cut out the page** | 110 |
| 112 | **Flatten curved pages** from their staff lines | 111 |
| 113 | **Even out light** | 110 |
| 114 | **Photo quality check** before any paid call | 110 |

The AI review layers of v6 (harmony, voice leading) were not in the approved
list and are not planned here.

## Step 6: orchestra and transposition

[v7](v7-instruments.md).

| # | Package | Needs |
|---|---|---|
| 115 | **Transposing parts**: `Part.transposition`, `concert_pitch`, correct MIDI and MusicXML | none |
| 116 | **Transposition from the sheet**: survey reads "in B", "in F"; shown and corrected on the confirm screen | 115 |
| 117 | **Many staves per system**: instrument groups, braces and brackets on large pages | none |
| 118 | **Instrument pairs on one staff**, joint by default | 117 |
| 119 | **Large pages** (**run**): read system by system so the answer isn't cut off | 117, 91 |
| 120 | **Reading with instruments** (**run**): staff instruments and transposition in the prompt | 116, 117 |
| 121 | **Instrument checks**: keys agree after transposition, notes in range | 115 |
| 122 | **Evaluation with instruments** | 115 |
