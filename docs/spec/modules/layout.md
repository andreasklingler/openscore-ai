# Module: page layout

[Back to overview](../README.md) · Roadmap: [v2 several parts](../roadmap/v2-several-parts.md), [v2 work packages](../roadmap/v2-work-packages.md) · Related: [note head check](note-head-check.md)

Before the AI reads a page, image analysis finds its layout: the systems on
the page, the staves in each system, the curly braces joining staves and the
bar lines of each staff. The prompt then says how many systems and staves to fill, and checks compare the AI's reading with what the image
shows. Plain image analysis, no AI and no cost ([A2](../roadmap/assumptions.md)).

The worker finds the layout while it prepares a page (`find_page_layout` in
`services/page_layout_finding.py`) and stores it with the page
([below](#stored-layout)); the evaluation runner finds it for the pages it
prepares. If the analysis of a page fails, the page has no layout and is read
without a hint. After the reading, staves are
[assigned to parts](#part-assignment).
[Braces](#how-braces-are-found) are reported but not used yet.

## Parts

```mermaid
flowchart TD
    image[/Page image/]
    analyze[Page analysis<br/>ink + staves<br/>imaging/]
    group[page_layout_from_staves<br/>imaging/page_layout.py]
    bars[find_staff_bar_lines<br/>imaging/bar_lines.py]
    braces[find_brace_groups<br/>imaging/braces.py]
    layout[/PageLayout<br/>domain/layout.py/]

    image --> analyze --> group --> layout
    group -- each staff --> bars --> group
    group -- each system --> braces --> group
```

- `domain/layout.py`: the typed layout, boxes relative to the page like
  `BoundingBox`.
  - `PageLayout`: `systems`, numbered 1, 2, ... from the top; empty when the
    page has no staff (no usable layout). `staff_counts` gives the staff count
    per system. `bar_lines_were_searched`: whether bar lines were looked for;
    without it no staff has bar lines and `measure_count` says nothing.
    `page_layout_from_staves` always sets it.
  - `SystemLayout`: `system_number`, `staves` (at least one, numbered 1, 2,
    ... from the top); `box` is the box around its staves. `brace_groups`: the
    staves joined by a curly brace, top to bottom, not overlapping (empty by
    default).
  - `BraceGroup`: `first_staff_number` and `last_staff_number`, at least two
    neighbouring staves. A square bracket makes no group.
  - `StaffLayout`: `staff_number` in its system, `box` from the staff's left
    to its right end and from its top line to its bottom line (around both
    ends on a slanted staff; ledger lines lie outside). `bar_lines`: the bar
    lines that end a measure, left to right (empty by default).
    `ends_with_bar_line`: no music follows the last bar line.
    `measure_count`: one per bar line, plus one for the music after the last
    bar line unless it closes the staff; 1 without bar lines.
  - `BarLinePosition`: `box` from the stroke's left to its right edge and
    from the staff's top to its bottom line; `is_joined_to_staff_below` where
    the stroke runs on through the gap to the next staff of the system (never
    on the bottom staff).
- `imaging/page_layout.py`: `page_layout_from_staves(ink, staves)` takes the
  staves of `find_staves` (see [note head check](note-head-check.md#parts))
  and groups them, in three steps; then finds the braces of each system and
  the bar lines of each staff.
- `imaging/bar_lines.py`: `find_staff_bar_lines(ink, staff_in_system)` for one
  staff with its neighbours in the system (`StaffInSystem`).
- `imaging/braces.py`: `find_brace_groups(ink, placed_staves)` for the staves
  of one system.
- `imaging/stroke_tracing.py`: which ink in a window belongs to strokes running
  from its first to its last row, following the pen row by row.
- `imaging/staff_ink.py`: ink between a staff's lines (note head on a
  stroke, music in a stretch of staff); rows within half the staff's measured
  line thickness of a line's center, plus one row (note head) or two rows
  (music, so a slightly wavy line on a long empty stretch is not music), are
  skipped as the line.
- `imaging/staff_geometry.py`: line heights along a staff, leaning ink and
  column ranges, shared by these modules.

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

## How bar lines are found

All lengths are in the staff's own staff spaces.

1. **Columns crossing the staff.** A column is part of a bar line where ink
   covers at least 90% of the rows from the top to the bottom line, counting
   ink up to a quarter space left or right (hand-drawn strokes lean).
2. **Stays at the staff.** The stroke must not have ink in half or more of
   the band 1 to 2 spaces above the top line, or below the bottom line,
   unless it runs on through 90% of the gap to the neighbouring staff of its
   system there. A stem of a note far outside the staff reaches out; a bar
   line drawn across the system joins.
3. **No note head on it.** Rows between the staff lines (the lines' own
   rows skipped) that are more than half a space wider than the stroke within
   0.75 spaces of it, a quarter space of rows in a row, mean a filled note
   head sits on the stroke: a long stem, not a bar line.
4. **Double bar lines.** Strokes at most one space apart are one bar line.
5. **Opening line.** A stroke starting within one space of the staff's left
   end opens the system and ends no measure.
6. **Closing bar line.** The last bar line closes the staff unless the stretch
   from half a space right of it to the staff's end has ink between the lines
   (the lines' own rows skipped) covering 0.15 square spaces or more; a
   whole rest hanging from a line covers about 0.4.

| Staff | Bar lines | Measures |
|---|---|---|
| bar lines and a closing bar line at the end | all but an opening line | one per bar line |
| music after the last bar line | all | one more |
| empty staff after the last bar line (printed paper) | all, closes the staff | one per bar line |
| no bar line | none | 1 |
| bar lines drawn through the whole system | joined to the staff below, except on the bottom staff | same in every staff |

Checks on the reading (WP48) compare the measures read with `measure_count`,
not with the number of bar lines: the opening line is left out and a closing
bar line ends the last measure, so the two differ by design.

## How braces are found

Braces are looked for in each system once it is grouped, from 3 staff spaces
left of the staves' left ends (a brace may stand outside a choir bracket) to
1.5 spaces right of them. Only strokes that run all the way through the looked-at
rows count, with breaks of up to 0.15 spaces, so labels and clefs beside them
are left out.

1. **Strokes in each gap.** How many strokes lie side by side in the gap
   between two staves. Beside the line that opens the system, a brace is one
   stroke more.
2. **Which staves can share a brace.** A run of 2 to 4 neighbouring staves
   whose gaps all have the same number of strokes, at least one. The gap between
   a choir and a piano has only the opening line, so it ends the group.
3. **The shape.** Each of the strokes is followed from 2 spaces below the
   group's top line to 2 spaces above its bottom line (hand-drawn braces may stop
   short). Its left edge is smoothed, so staff lines don't count, and its lean is
   taken out. It is a brace if it has
   - **a tip**: in the middle half of its height, a point at least 0.25 spaces
     left of the edge within 1 space above and below it;
   - **no second tip**: further than 2.5 spaces from it, no point juts out more
     than half as far; a shaky line has several;
   - **two bent arms**: on each side the edge is furthest right within 2.5
     spaces of the tip and bends back left beyond it, by at least 0.08 spaces on
     each side and 0.3 on both together. A straight line or bracket with a mark
     touching it has a tip but no bent arms.
4. **Widest first.** The middle staves of a brace around four look like a
   braced pair, so the widest group wins and groups never overlap.

| System start | Brace groups |
|---|---|
| opening line only, or a square bracket, also with a mark touching it | none |
| brace, with or without an opening line | the staves it joins |
| choir bracket above a piano brace | the piano staves |
| brace around an organ's manuals, pedal staff below | the manuals only |
| brace around all three organ staves | the three staves |
| two braces below each other | two groups |
| braced pair in a choir bracket, brace left or right of the bracket | the braced pair |

Tried on engraved pages (Verovio) with these starts, all right except that a
brace right of the bracket was only tried on drawn test pages, and on a
handwritten closed score with a brace and no opening line, both systems right.
Of six flatter braces on a leaning phone photo, tested one by one, four had the
shape; photos come in [v6](../roadmap/v6-photos-and-ai-review.md).

## Part assignment

After the AI has read the pages, `staff_assignments_from_pages`
(`domain/part_assignment.py`, pure) decides which part each staff belongs to.
It works on the read `MultiStaffPage`s, not on the image layout, because the
part labels come from the reading.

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
  One entry in v2; in v3 one per voice number read on the staff.
- **Unexpected staff counts.** The expected count is the one most systems of
  the sheet have, the larger one on a tie. Every page with a system that
  differs gets one `StaffCountMismatch`: page number, expected count and the
  count per system. In a differing system the position alone decides, so its
  part mapping is a guess (`guessed_system_numbers`), and the page issue made
  from this data must say so.

- **After a page retry** the assignment is worked out again from all read
  pages, the retried one included, so the result doesn't depend on the order of
  retries:
  - Every staff read before keeps its part, because its place in its system
    decides. So element ids, and the decisions on them, stay valid.
  - Names can change, only when the retried page now holds the sheet's first
    system: `Part 1` becomes `Soprano`. If that system prints no labels but a
    later page does, the names go back to `Part 1`, `Part 2`, as if all pages
    had been read at once.
  - The part count can grow. If a system of the retried page has more staves
    than all others, a new part `P(k+1)` appears, and every other page gets
    padded measures for it, which are flagged.

### Mapping per system (v3)

Used since the [v3](../roadmap/v3-shared-staves.md) switch (package 72). The part
assignment by position above is the v2 path, which is no longer used.
`staff_mapping_from_readings` (`domain/staff_mapping.py`, pure) maps each
system's staves to the **lines** of the score, one line per staff the sheet
has, in score order. It takes one `StaffReading` per staff of the sheet.

- The first system with the most staves sets the lines.
- Every other system is aligned with the lines in order, so a line it leaves
  out is skipped. A staff goes where, in this order of weight, the printed
  label names the same singers, the clef matches the line's last printed
  clef, the brace matches, and the previous system also showed the line.
- Labels are compared by the singers they name (`domain/part_labels.py`):
  `S.` and `Sopran` are the same, `S. A.`, `S/A` and `SA` name two. A number
  that is not printed fits any (`S.` fits `Sopran 1`). Staves
  whose labels name different singers never share a line. Other text can
  only confirm a line, never rule it out, since the AI may misread it.
- A staff that fits no line becomes a new line between its neighbours. In a
  system that shows none of the lines so far, the voices in the labels place
  it (soprano, alto, tenor, bass).
- A staff is a **guess** when another line, or a new one, would fit just as
  well, or when it opens a new line although its singers already have one.
  `StaffMapping.guessed_positions` lists these staves, and each page with such a
  staff gets a `guessed_part` issue.

### Parts from the lines (v3)

`part_assignment_from_mapping` (`domain/voice_assignment.py`, pure) turns the
lines into a `PartAssignment`. It is stored with the job.

- **Keyboard groups** first: the groups the user chose, then braced lines
  where the labels name one instrument (`domain/score/instrument_names.py`).
  A brace alone leaves the staves apart, and a staff the user chose anything
  for is never grouped on the brace. Staff n of the group is staff n of
  the part and holds its voices 2n-1 and 2n.
- **Shared staff.** A staff is shared when the user says so, when its label
  names two singers, or when more than half of its measures with notes hold
  two voices. The two-singer label wins over the measure count. It is split
  into an upper part (voice 1) and a lower part (voice 2) unless the user
  chose a joint part, which keeps voices 1 and 2 and names both (`S/A`).
- **Ids and names.** `Pk` is the k-th part in score order. A part is named by
  the printed singer or label, else `Part k`.
- `StaffLayoutChoice` (`domain/staff_layout_choice.py`) holds the user's
  choice per staff of the first system. Skipped staves are listed in
  `skipped_positions` and get no part; guessed staves in `guessed_positions`.
- Each `AssignedVoice` holds the voice number read on the staff, the part,
  the part's staff and the voice number in the part.

**After a page retry** (`extended_part_assignment`,
`domain/part_assignment_extension.py`) every staff read before keeps its parts, as
stored at the first reading, so ids stay. A staff of the retried page takes the
parts of an earlier staff on the same line, unless its system already uses them;
otherwise it gets new parts,
numbered after the existing ones. A part still named `Part k` takes a printed name
the retried page brings.

## Stored layout

Each page's layout is stored with the page, so the checks can read it on every
review run without analyzing the image again, and a page retry sends the same
layout and finds stored AI results by it.

```mermaid
flowchart LR
    layout[/PageLayout<br/>domain/layout.py/]
    repository[PageRepository<br/>storage/page_repository.py]
    stored[/StoredPageLayout<br/>storage/stored_page_layout.py/]
    row[(pages row<br/>page_layout_json)]

    layout <--> repository
    repository <-- convert --> stored
    stored <-- JSON --> row
```

- `save_page_layout(page, page_layout)` stores the layout, replacing an earlier
  one. `get_page_layout(page)` returns it, or `None` if none was stored. A
  layout without systems is stored too: the page was analyzed and has no staff.
- Preparing a page again drops its layout, which belongs to the earlier image,
  and finds it anew. A page retry keeps it: the image stays the same.
- The JSON carries its own **layout format version** (now 2), with the same
  rules as the [score format version](jobs-and-storage.md#data). Version 2
  added `brace_groups`; version 1 is still read, as a layout without braces.
- `bar_lines_were_searched` is stored with the layout, so a staff where no bar
  line was found differs from a layout made without looking for them.

## Open points

- A system that leaves out a resting part (soprano, tenor and bass without
  the alto) is mapped by position, so the tenor lands in the alto part. The
  page is reported, but not corrected. Settled in
  [v3](../roadmap/v3-shared-staves.md), which maps parts per system by labels
  (`S.`, `Ten.`), clefs and the previous system. The evaluation run shows how
  often this matters before then.
- If the first system itself leaves out a part, its labels name the wrong
  parts on the whole sheet (`Soprano`, `Tenor`, `Bass`, `Part 4`), while only
  that system is reported. Also settled in
  [v3](../roadmap/v3-shared-staves.md), including whether names come from the
  first system with the expected staff count instead.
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
  Brackets joining staves count as joining strokes.
- **A brace does not prove a keyboard part.** Two handwritten sheets draw a
  curly brace around choir staves in closed score (S/A over T/B) or around
  other groups of staves, so the layout only says which staves the brace joins.
  What makes a brace group one part is decided in
  [v3](../roadmap/v3-shared-staves.md#model-changes).
- A brace alone does not keep staves in one system: grouping runs first and
  needs a stroke straight enough to count as joining, or clear gap sizes. A
  braced pair with no opening line, no joined bar line and even gaps is split
  into two systems, and its brace is not found.
- A brace whose body runs along the opening line counts as one stroke with it.
  It can be missed, or the group can take in a neighbouring staff, such as an
  organ's pedal staff.
- A shaky line (swinging by about 0.05 spaces or more) that also has a mark
  touching it near its middle can still look like a brace, and so can a line
  shaking quickly and irregularly by about 0.25 spaces without any mark.
- A label touching the brace itself can hide it: it looks like a second tip.
- Bar lines: a hollow note head on a stem as tall as the staff is not
  caught by the note head test (its ring is thin beside the stem), so such a
  stem counts as a bar line. An accidental or note touching a bar line, or
  lyrics right below it, can hide the bar line. The measure count check
  (WP48) shows such misses; the evaluation run counts them.
- Music after the last bar line is ink between the lines: a measure whose
  notes all lie above or below the staff (stems included) is not seen, and
  wavy lines drifting more than two pixels off their fitted course can look
  like music on a long empty stretch.
- A start-repeat bar line right after the clef and key at a system start
  counts as ending a measure and adds one to `measure_count`.
- Thresholds are first guesses from synthetic pages; they are checked on the
  evaluation set with hand-marked systems.
