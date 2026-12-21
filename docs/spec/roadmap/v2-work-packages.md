# v2 work packages

[Back to v2](v2-several-parts.md) · [Back to roadmap](README.md) · [v1 packages](../work-packages.md)

[v2](v2-several-parts.md) split into packages, in the same format and process
as the [v1 packages](../work-packages.md#how-a-package-is-done): one package
= one feature = one PR, under about 400 changed lines with tests, reviewed by
the code-reviewer agent against the conventions and the pages it names.

## Design decisions for v2

Settled here so packages can start; each is small enough to revisit after
the first evaluation run.

- **Whole pages first.** v2 reads one page per call, as v1 does, but tells
  the AI the layout it must fill. Reading per system crop is added only if
  the evaluation shows whole pages are not good enough ([A1](assumptions.md)).
- **Layout from image analysis.** Staves come from the existing
  `find_staves` (`app/imaging/staff_lines.py`). Systems and bar lines are
  found the same way, without AI ([A2](assumptions.md)). Layout lives in
  `app/imaging/` (pixels) and `app/domain/layout.py` (the typed
  `PageLayout`, `SystemLayout`, `StaffLayout`, `BarLinePosition`, boxes
  relative to the page like `BoundingBox`).
- **Every system shows every part, one staff each.** Parts left out of a
  system come in v3. A page whose systems have different staff counts gets a
  page issue and is read without a layout hint.
- **Parts are staff positions.** Part *k* is the *k*-th staff of every
  system. Names come from the labels the AI reads on the first system
  (`Soprano`, `S.`, ...), else `Part 1`, `Part 2`, ...
- **Element ids stay as in v1**, with the part number from the staff
  position (`P2-pg3-m2-v1-e4`).
- **Unequal measure counts.** A `Score` needs the same measure count in
  every part. Where one staff in a system has fewer measures than the
  others, assembly pads it with empty measures (box: the staff's box in that
  system) and the checks flag them, so the user sees the gap instead of a
  silent shift.
- **Metadata.** The page output gains nullable `title`, `composer` and
  `date_text`, filled only where printed. The first non-empty value from the
  lowest page wins. `Score.date_text` is new (optional, additive).
- **Output schema and prompt** get new versions (`transcription/v2`), so
  every stored page is read again once, on purpose.
- **Not in v2:** the [sheet survey](sheet-survey.md) and its confirm step
  (a v2 add-on once the core works), shared staves, lyrics.

## Order

```mermaid
flowchart TD
    w1[Wave 1<br/>31 Systems, 40 Voice ranges, 43 Metadata fields,<br/>44 Evaluation with parts, 45 Parallel pages, 46 Timing in report]
    w2[Wave 2<br/>32 Bar lines, 33 Multi-staff output]
    w3[Wave 3<br/>34 Prompt with layout, 35 Part assignment]
    w4[Wave 4<br/>36 Multi-part assembly]
    w5[Wave 5<br/>37 Worker reads several parts, 42 Export with parts]
    w6[Wave 6<br/>38 Cross-part checks, 39 Alignment check, 41 Review with parts]

    w1 --> w2 --> w3 --> w4 --> w5 --> w6
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 31 | **Systems on a page**: `app/domain/layout.py` types; `page_layout_from_staves` groups the staves of `find_staves` into systems (a bar line joining staves, else a gap larger than the usual gap between staves); tests on synthetic pages | [v2 flow](v2-several-parts.md#flow), [A2](assumptions.md) | none |
| 32 | **Bar lines**: find bar line positions per system (vertical strokes through all staves of a system, or through one staff where systems are not joined); `BarLinePosition`; measures per staff from bar lines | [v2 flow](v2-several-parts.md#flow) | 31 |
| 33 | **Multi-staff output schema**: new schema version; page output holds `staves` (system number, staff number in the system, printed part label, measures) and nullable `title`, `composer`, `date_text`; `transcribed_page_from_ai_output` returns measures per staff; `require_ai_output_converts` updated | [v2 flow](v2-several-parts.md#flow), design decisions above | 31 |
| 34 | **Prompt with layout**: prompt `transcription/v2`; `PageTranscriptionRequest` gains an optional `PageLayout`; the prompt states systems, staves per system and, where found, measures per staff; without a layout it asks the AI to find them | [v2 flow](v2-several-parts.md#flow) | 32, 33 |
| 35 | **Part assignment**: `StaffAssignment` and `staff_assignments_from_pages` (staff position to part, names from first-system labels, fallback names); page issue when staff counts differ between systems | [pipeline checks](pipeline.md#checks-per-checkpoint) | 31, 33 |
| 36 | **Multi-part assembly**: `assemble_score_from_pages` builds one `Part` per assigned part, same measure indexes in all parts, pads unequal counts with empty measures, sets metadata; replaces `PartIdentity` with the assignments | [v2 flow](v2-several-parts.md#flow), design decisions above | 35, 43 |
| 37 | **Worker reads several parts**: `transcribe_sheet_pages` runs layout analysis per page, passes it to the stage, assembles with part assignment; page retry keeps the assignment of the first read | [v2 flow](v2-several-parts.md#flow) | 34, 36, 45 |
| 38 | **Cross-part checks**: measures per staff vs bar lines found, padded measures, key signatures agree across parts; new `IssueLevel.system` and optional `region` on `ReviewIssue` | [pipeline checks](pipeline.md#checks-per-checkpoint), [a checkpoint](pipeline.md#a-checkpoint) | 32, 37 |
| 39 | **Alignment check**: notes that sound together in different staves of a system sit at about the same x position; flags the measure where the first one is off; threshold as a setting | [pipeline checks](pipeline.md#checks-per-checkpoint), [A4](assumptions.md) | 37 |
| 40 | **Voice ranges**: `VoiceType` (soprano, alto, tenor, bass) from the part name; `check_extreme_pitch` also flags notes outside the voice type's usual range; unknown names keep today's ledger-line check | [pipeline checks](pipeline.md#checks-per-checkpoint) | none |
| 41 | **Review with parts**: issue list shows the part name and can be filtered by part; rendered score shows all parts; highlights in the right staff; tests with a two-part sample | [v2 review screen](v2-several-parts.md#review-screen) | 37 |
| 42 | **Export with parts**: MusicXML with one part per `Part` and its name; MIDI one track per part; title, composer and `date_text` in MusicXML `work`, `identification` and `credit` | [v2 export](v2-several-parts.md#export) | 36, 43 |
| 43 | **Metadata fields**: `Score.date_text` (optional), stored score round trip (new optional field keeps the format version), shown in the review title row | [metadata](sheet-survey.md#metadata) | none |
| 44 | **Evaluation with parts**: answer keys with several parts (one staff and voice each); lines paired by part position and voice number; report per part and in total | [v2 evaluation](v2-several-parts.md#evaluation-and-exit-criteria) | none |
| 45 | **Parallel pages**: `transcribe_sheet_pages` reads up to `OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES` pages at once (default 3); progress and stored results per page unchanged; budget can overshoot by up to that many calls | [speed and cost](sheet-survey.md#speed-and-cost) | none |
| 46 | **Timing in the report**: the evaluation report gains seconds per page and cost per page per setup | [benchmarking](assumptions.md#benchmarking-cost-and-quality) | none |

## When v2 is done

All packages merged, then an evaluation run on 3 to 5 open-score choir
sheets with answer keys from Andreas, against the
[exit criteria](v2-several-parts.md#evaluation-and-exit-criteria). The run
decides whether reading per system crop (A1) and the sheet survey come next.
