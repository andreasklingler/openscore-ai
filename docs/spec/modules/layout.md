# Module: page layout

[Back to overview](../README.md) · Roadmap: [v2 several parts](../roadmap/v2-several-parts.md), [v2 work packages](../roadmap/v2-work-packages.md) · Related: [note head check](note-head-check.md)

Before the AI reads a page, image analysis finds its layout: the systems on
the page and the staves in each system. The prompt then says how many systems
and staves to fill, and checks compare the AI's reading with what the image
shows. Plain image analysis, no AI and no cost ([A2](../roadmap/assumptions.md)).

Built so far: systems and staves (WP31). Bar lines (WP32), part assignment
(WP35) and the stored layout (WP47) extend this page. Nothing in the live
pipeline uses the layout yet; WP37 switches it on.

## Parts

```mermaid
flowchart TD
    image[/Page image/]
    analyze[Page analysis<br/>ink + staves<br/>imaging/]
    group[page_layout_from_staves<br/>imaging/page_layout.py]
    layout[/PageLayout<br/>domain/layout.py/]

    image --> analyze --> group --> layout
```

- `domain/layout.py`: the typed layout, boxes relative to the page like
  `BoundingBox`.
  - `PageLayout`: `systems`, numbered 1, 2, ... from the top; empty when the
    page has no staff (no usable layout). `staff_counts` gives the staff count
    per system.
  - `SystemLayout`: `system_number`, `staves` (at least one, numbered 1, 2,
    ... from the top); `box` is the box around its staves.
  - `StaffLayout`: `staff_number` in its system, `box` from the staff's left
    to its right end and from its top line to its bottom line (around both
    ends on a slanted staff; ledger lines lie outside).
- `imaging/page_layout.py`: `page_layout_from_staves(ink, staves)` takes the
  staves of `find_staves` (see [note head check](note-head-check.md#parts))
  and groups them, in three steps.

## How staves are grouped into systems

1. **Staff extent.** A column belongs to a staff where at least 4 of its 5
   lines have ink (within a row). The longest run of such columns, with breaks
   of up to 2 staff spaces, is the staff. A label or clef covers a few line
   heights at most, so it does not widen the staff.
2. **Each gap between neighbouring staves.** Its height in staff spaces is
   measured in the middle of the columns both staves cover. It is **joined by
   a stroke** where one column, within a staff space of those columns, has ink
   over at least 90% of the gap: a bar line or the line at the start of a
   system. A stem reaching into the gap does not cover it.
3. **Where a new system starts** (`starts_new_system`):
   - a stroke through a gap always keeps the two staves in one system;
   - where the gaps differ, a gap at least 1.5 times the narrowest gap on the
     page starts a new system;
   - where all gaps are about the same, the strokes decide alone: unjoined
     staves start a new system. A page of evenly spaced staves with no stroke
     between them (a single melody line, as in v1) gives one system per staff.

| Page | Result |
|---|---|
| evenly spaced, no strokes | one staff per system |
| narrow gaps inside systems, wide ones between | systems split at the wide gaps |
| evenly spaced, strokes join the staves of each system | systems split where no stroke joins |
| a stroke through a wide gap | stays one system |

## Open points

- Evenly spaced choir staves with no stroke between them read as one system
  per staff, so the page would be read as a single part. How often choir
  pages look like this is measured in the evaluation run (A2); if it happens,
  the AI's layout or the sheet survey's part count decides instead.
- A page whose gaps vary by chance (lyrics under some staves, uneven
  handwriting) by 1.5 times or more is split there; WP35's page issue for
  systems with different staff counts catches it.
- Braces are curved and are not taken for joining strokes; brackets are.
- Thresholds are first guesses from synthetic pages; they are checked on the
  evaluation set with hand-marked systems.
