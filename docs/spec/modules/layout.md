# Module: page layout

[Back to overview](../README.md) · Roadmap: [v2 several parts](../roadmap/v2-several-parts.md), [v2 work packages](../roadmap/v2-work-packages.md) · Related: [note head check](note-head-check.md)

Before the AI reads a page, image analysis finds its layout: the systems on
the page and the staves in each system. The prompt then says how many systems
and staves to fill, and checks compare the AI's reading with what the image
shows. Plain image analysis, no AI and no cost ([A2](../roadmap/assumptions.md)).

Built so far: systems and staves (WP31). Bar lines (WP32), part assignment
(WP35, [below](#part-assignment)) and the stored layout (WP47) extend this page. Nothing in the live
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
   shorter than 2 staff spaces, is the staff. A label or clef covers a few
   line heights at most, so it does not widen the staff. Beyond the strips it
   was found in, a staff's lines are continued along the straight line through
   its samples, so slanted staves keep their full length.
2. **Each gap between neighbouring staves.** Its height in staff spaces is
   measured in the middle of the columns both staves cover. It is **joined by
   a stroke** where, within a staff space of those columns, ink covers at
   least 90% of the gap's rows in one column, counting ink up to a quarter
   space left or right (hand-drawn strokes lean): a bar line or the line at
   the start of a system. A stem reaching into the gap does not cover it.
3. **Where a new system starts** (`new_system_flags_from_gaps`):
   - a stroke through a gap always keeps the two staves in one system;
   - the gaps split systems only where they clearly fall into two sizes: the
     wide gaps are at least 1.5 times the usual (median) gap and at least 1.5
     times every narrow gap, and the split gives every system the same staff
     count. Gaps of zero or less (staves found overlapping) count as narrow;
   - otherwise the strokes decide alone: unjoined staves start a new system.
     A page with no strokes between its staves (a single melody line, as in
     v1) gives one system per staff, even with uneven handwritten gaps.

| Page | Result |
|---|---|
| evenly or unevenly spaced, no strokes | one staff per system |
| narrow gaps inside systems, clearly wider ones between | systems split at the wide gaps |
| two gap sizes, but the split would give unequal systems | strokes decide |
| strokes join the staves of each system | systems split where no stroke joins |
| a stroke through a wide gap | stays one system |

## Part assignment

After the AI has read the pages, `staff_assignments_from_pages`
(`domain/part_assignment.py`, pure) decides which part each staff belongs to.
It works on the read `MultiStaffPage`s, not on the image layout, because the
part labels come from the reading. Not live until WP37.

```mermaid
flowchart LR
    pages[/MultiStaffPages<br/>domain/pages.py/]
    assign[staff_assignments_from_pages<br/>domain/part_assignment.py]
    result[/PartAssignment/]
    parts[/parts<br/>id and name/]
    staves[/StaffAssignment<br/>one per staff/]
    mismatches[/StaffCountMismatch<br/>one per doubtful page/]

    pages --> assign --> result
    result --> parts
    result --> staves
    result --> mismatches
```

- **Which part.** The k-th staff of every system belongs to part `Pk`, the id
  the page conversion already uses in element ids (`part_id_for_staff`).
- **How many parts.** As many as the largest system has staves, so no staff
  that was read is dropped. A system with fewer staves leaves the last parts
  without a staff there; [assembly](transcription.md#assembly-with-several-parts)
  fills them with padded measures.
- **Names.** The labels printed at the first system of the lowest page that
  has one, as printed (`Soprano`, `S.`); a part without a label there is
  `Part k`. Labels of later systems are not used.
- **`StaffAssignment`**: `position` (page, system and staff number) and
  `voices`, the parts on the staff: part id and staff number within the part.
  One entry in v2, two on a shared staff in v3.
- **Unexpected staff counts.** The expected count is the one most systems of
  the sheet have, the larger one on a tie. Every page with a system that
  differs gets one `StaffCountMismatch`: page number, expected count and the
  count per system. In a differing system the position alone decides, so its
  part mapping is a guess (`guessed_system_numbers`), and the page issue made
  from this data must say so.

## Open points

- A system that leaves out a resting part (soprano, tenor and bass without
  the alto) is mapped by position, so the tenor lands in the alto part. The
  page is reported, but not corrected. Follow-up package: where such a system
  has its own labels (`S.`, `Ten.`), match them to the first system's names
  (case-insensitive prefix) and use the position only without a match. The
  evaluation run shows how often this matters.
- If the first system itself leaves out a part, its labels name the wrong
  parts on the whole sheet (`Soprano`, `Tenor`, `Bass`, `Part 4`), while only
  that system is reported. The same follow-up decides whether names should
  come from the first system with the expected staff count instead.
- Choir staves with no stroke between them and no clearly wider gap between
  systems read as one system per staff, so the page would be read as a single
  part. How often choir pages look like this is measured in the evaluation
  run (A2); if it happens, the AI's layout or the sheet survey's part count
  decides instead.
- A melody page whose gaps happen to fall into two clear sizes with equal
  systems (for example lyrics under every second staff) is split into
  systems of two staves. No later check catches this, since the staff counts
  are equal; the evaluation run shows whether it happens.
- A brace or bracket drawn within two staff spaces of the staff's left end
  covers all five line heights and widens the staff's box to include it.
  Brackets joining staves count as joining strokes; curved braces are not
  tested yet.
- Thresholds are first guesses from synthetic pages; they are checked on the
  evaluation set with hand-marked systems.
