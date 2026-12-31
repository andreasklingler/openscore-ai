# Module: note head check

[Back to overview](../README.md) · Stage: [Rule checks](../stages/4-rule-checks.md) · Related: [rule checks module](rule-checks.md), [review module](review.md)

The AI sometimes reads a note one line or space too high or too low, and
handwritten heads often sit half on a line. This review layer measures every
note head on the page image with plain image analysis (no AI, no cost) and
flags notes whose head sits elsewhere than their pitch says. It never changes a
note: the user decides, as for every other issue. (The one automatic change in
the app is the [pre-correction](rule-checks.md#pre-correction) of bars that do
not add up.) Asked for by Andreas after
the first test sheets (2026-12-21).

## Parts

```mermaid
flowchart TD
    service[Review service]
    cache[PageAnalysisCache<br/>services/]
    analyze[Page analysis<br/>ink + staves<br/>imaging/]
    layer[NoteHeadPositionLayer<br/>imaging/]
    measure[Measure head<br/>in the note's box]
    issues[/ReviewIssue list/]

    service -- "page image hashes" --> cache --> analyze
    service -- "score, analyzed pages" --> layer --> measure --> issues
```

- `app/imaging/` is a new layer: pure functions on numpy arrays, no I/O. It
  imports `domain` only; only `services` imports it.
  - `page_pixels.py`: decode the PNG, ink mask by Otsu's threshold.
  - `staff_lines.py`: `find_staves(ink)`. The page is cut into 12 vertical
    strips; runs of rows that are at least 35% ink are line rows, minus runs
    more than twice as thick as the usual one (beams); five rows one usual gap
    apart form a staff (strokes between the lines are skipped). Each staff
    keeps its line heights per strip, so slanted and curved lines are
    followed; a strip off the robust straight line through the others by half
    a space or more (a stroke taken for a line) is left out for that staff.
  - `note_heads.py`: `staff_of_box` (the staff within six ledger lines of the
    box; when two reach it, the one whose lines the box lies on, else none)
    and `measured_staff_position(ink, staff, box)`: inside the AI's box,
    widened by a quarter space, staff and ledger line pixels with no ink right
    above or below are cleared, columns taller than 1.5 spaces (stems, bar
    lines) are cleared, and the largest ink shape is the head. Its rows at
    least half a space wide give the head's top and bottom; the center, in
    half spaces above the bottom line, is the measured staff position (same
    scale as `staff_position`). None when the box holds no head-sized shape or
    a second shape at least half as large.
  - `ledger_lines.py`: `read_outside_note(ink, staves, box)` for filled heads
    outside the staff. Hand writers do not keep the line spacing there, so the
    distance does not tell D from C; the short ledger lines are counted
    instead (none, through the head, or between head and staff). The head is
    found first: solid ink at one end of the stem, left of it at the lower end
    or right of it at the upper end, so that flags, beams and short lines are
    not taken for it. A line through the head must stick out on both sides of
    it, so a wide head or one touching its neighbour is not a line. The staff's
    outer lines are moved onto nearby ink, because curved lines can leave the
    fitted height. The staff is the one from which the lines add up. If a head
    is found but its lines cannot be counted, the note is not flagged. A head
    on the five lines, or none found, is left to the distance measurement.
  - `note_head_check.py`: the layer. For each note with a clef in force
    (effective signatures, so `treble_octave_down` counts), it compares the
    measured position with `staff_position(pitch, clef)`.
- `services/checking/page_analysis_cache.py`: analyzed pages by image hash, in memory,
  least recently used dropped after 64 pages; the ink is kept bit-packed. Only
  pages in the score are analyzed. A
  page image never changes for its hash, so entries never go stale. Loading
  and measuring run in worker threads, off the event loop.

## Findings

| Distance between measured and read position | Message | Suggested fix |
|---|---|---|
| below `unclear_distance` (0.75 by default) | none | |
| from `unclear_distance` to below `wrong_position_distance` (0.75), only when set lower | the head lies between two lines or spaces | the neighbouring position on the measured side |
| `wrong_position_distance` (0.75) and more | the head sits where another pitch is written | the nearest measured position |

- Check name `note_head_position`, level element, finding key `position` for
  both findings. The key never contains a pitch, so the issue keeps its id when
  the pitch changes: after an accept or a keep, the decision hides it for good.
- The suggested pitch takes letter and octave from the position and the clef,
  and the alteration from the key signature in force
  (`pitch_at_staff_position` in `domain/score/instruments/staff_position.py`). Accidentals
  written in the measure are not measured (v1).
- Skipped rather than guessed: notes without a clef in force, notes on a page
  whose image is missing or unreadable (logged as a warning), notes outside
  every staff, and boxes without exactly one head.

## Writer habits

A piece can name its writer (whose handwriting). From the user's corrections in
the writer's other pieces the app learns habits: a note at one staff position
read one or two positions too high or too low. A kind corrected three times is a
habit. Notes read where a habit would put them, whose head cannot be measured,
are shown too (check `writer_habit`, suggested fix: the pitch the habit points
to). Measurable heads stay with the check above. The writer's habits can be
switched off per piece, and they are off with this check.

- `domain/learning/`: compares the first reading with the current score for the
  notes replaced in bars the user settled, so AI changes the user kept there
  count too, and tied notes count one each. Nothing is stored beyond the
  corrections, so a deleted piece no longer teaches anything.
- A note the user put in or changed is never shown as a habit.
- `imaging/notes/writer_habit_check.py`: the layer.
- `services/review/writer_habits.py`: gathers the habits per writer; each
  piece's result is kept in memory until its score changes.

## Settings

`OPENSCORE_REVIEW_NOTE_HEAD_CHECK_ENABLED` (true),
`OPENSCORE_REVIEW_NOTE_HEAD_UNCLEAR_DISTANCE` (0.75),
`OPENSCORE_REVIEW_NOTE_HEAD_WRONG_POSITION_DISTANCE` (0.75), grouped with the
rule check settings in `ReviewCheckSettings`.

## Tuning and open points

- Unclear heads are not flagged by default (both distances 0.75). On Andreas's
  first two test pages, 17 of 18 review issues came from this check and he
  accepted 2. 15 of the 17 heads measured 0.4 to 0.7 positions off, so at
  least 13 of those were read right. Hand-drawn heads are often off-center, and the AI's boxes
  include the stem. Setting `unclear_distance` lower brings the unclear
  finding back.

- The AI's boxes are rough, so false flags are the main risk. The thresholds
  are first guesses from the first test sheets (bar 13 of test set 1 measures
  0.05, the AI read -1). They are tuned on the evaluation set with the
  [flag score](evaluation.md#flag-score) of the note head check, not with
  `flagged_issue_count` (which counts rule check issues per sheet). A flagged
  note that is wrong is a hit, a flagged note that is right is a false flag.
  Each threshold pair is one evaluation run, and the pair with the most hits at
  a false-flag share below one in five is chosen.
- A thick short line through a head can merge with it and go unseen; the note
  then reads one position off (one of 42 judged notes).
- Writers often let the first head below or above the staff hang about a
  space out. With no short line, a plain head (no row wider than 1.15 spaces)
  is counted as just outside up to 1.2 spaces; a wider one only up to 0.85, as
  a line through it could have been missed. A narrow head whose line was not
  seen would read one position off.
- A short line that barely sticks out beside its head is not seen.
- A box that holds both a head on the staff and one outside it (two chord
  notes with slightly different boxes) is read as the outside head, so the
  note on the staff can be flagged wrongly.
- Half and whole notes are not counted (a hollow head's rim looks like a
  short line); they are measured by distance as before.
- The counting rules were checked on 42 judged notes of one three-page sheet.
  Measure them on other writers before relying on them.
- Box precision on real readings is not measured yet; if boxes often miss the
  head, the layer finds nothing rather than wrong things.
- Chord notes are measured one by one. Chord notes that share their box with
  another note of the chord are not checked at all. Thresholds are untested on
  chords.
- Open: measure how often the AI gives chord notes identical boxes.
- Not measured yet: accidentals, notes with two heads in one box.
- Several staves per part (piano, grand staff, later versions): the staff is
  chosen by geometry, the clef by the voice's staff number. A box between two
  staves that both reach it is skipped, but a note with many ledger lines can
  still be measured against the other staff. Before parts get more than one
  staff, the layer must match the measured staff with the voice's staff.
