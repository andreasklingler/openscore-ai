# v2: several parts

[Back to roadmap](README.md) · Next: [v3 shared choir staves](v3-shared-staves.md)

Implementation plan: [v2 work packages](v2-work-packages.md).

## Goal

Read an **open score**: several parts, each on its own staff, one voice per
staff, notes and rests only. Example: a four-part choir piece with soprano,
alto, tenor and bass on four staves, with systems over several pages.

This is the step from "a line of notes" to "a page of systems", so it brings
the layout stage and the first cross-part checkpoints. Everything later
builds on it.

## Scope

| In | Out (later versions) |
|---|---|
| 2 to 8 parts, one staff each, one voice per staff | two voices on one staff, chords ([v3](v3-shared-staves.md)) |
| Part names from the first system's labels | parts left out of a system ([v3](v3-shared-staves.md)) |
| Systems across several pages | lyrics, dynamics ([v4](v4-text-and-expression.md)) |
| Choir parts, same key for all | instruments, transposition ([v7](v7-instruments.md)) |

## Flow

```mermaid
flowchart TD
    images[/Page images/]
    layout[Find the layout<br/>systems, staves, bar lines]
    assign[Assign staves to parts]
    read[Read each page<br/>or system, see A1]
    assemble[Assemble one score<br/>all parts]
    checks[Checkpoints and<br/>rule checks]

    images --> layout --> read --> assign --> assemble --> checks
```

- **Layout.** Finds the systems on a page, the staves in each system with
  their boxes, and the bar line positions per system. Image analysis first
  ([A2](assumptions.md)); the AI only where that fails.
- **Sheet survey** (add-on after this flow is built, [sheet survey](sheet-survey.md)):
  metadata and the part list from the first music page, optionally
  confirmed by the user, who can also skip parts.
- **Read.** The prompt gets the layout: the systems and how many staves each
  has (not the measure counts, which a check compares afterwards). The AI
  fills in the music per staff and reads the part labels at the first system.
  A new output schema version groups measures by staff.
- **Assign staves to parts.** The first system names the parts (labels like
  "Sopran", "Alt"). Later systems take the same order. The result is one
  `StaffAssignment` per staff.
- **Assemble.** `assemble_score_from_multi_staff_pages` joins pages into one
  `Score` with one `Part` per assigned part. Measure indexes are the same in
  every part.

## Model changes

All additive:

- `PageLayout`, `SystemLayout`, `StaffLayout`, `BarLinePosition`,
  `StaffAssignment` as a new model level (see [pipeline](pipeline.md#new-model-levels)).
- `Part.name` is filled from the label; a new optional `Part.abbreviation` comes in v2.x.
- `Provenance` gains an optional `system_number`, so the review can show the
  whole system around an element.

## New checks

From the [checkpoint table](pipeline.md#checks-per-checkpoint), marked v2:
staff count and part order per system, bar lines per staff, measures per staff,
key and time signatures agree across parts,
horizontal alignment of simultaneous notes, equal measure count across parts,
and range per voice type (a soprano note below G3 is suspicious; this
extends the existing `check_extreme_pitch`).

## Review screen

- The rendered score shows all parts; a highlight marks the element in its
  staff on the page image.
- Issues can be filtered by part.
- Layout issues ("system 2 on page 3 seems to have 5 staves, expected 4")
  are shown in v2. A fix for them (the user picks the right staff count or
  part mapping, and the page is read again) comes in v2.x.

## Export

MusicXML with several parts (already supported by music21); MIDI with one
track per voice line, named after its part, so each voice can be muted or
played alone.

## Evaluation and exit criteria

- Answer keys: 3 to 5 short open-score pieces (SATB), at least one over two
  pages, written by hand in MuseScore.
- The evaluation extension is built (WP44): the answer-key reader accepts
  several parts, the comparison pairs lines by part position and voice
  number, and the report gives numbers per part and the part mapping per
  system ([evaluation module](../modules/evaluation.md#part-mapping)).
- Exit (proposal): `pitch_accuracy` and `length_accuracy` per part no more
  than 5 percentage points below v1's single-line results; part mapping
  correct on every system of the set.
- Assumptions tested: A2, A3, A4, A12 in the v2 run; A1 and A8 need runner
  options that come in v2.x ([work packages](v2-work-packages.md#when-v2-is-done)).

## Open

- Whether reading goes per page or per system is decided by A1.
- Whether the user confirms the part mapping before reading (one extra click,
  saves paid re-reads) or only when a checkpoint fails.
