# 4. Assembling the score

[Back to the overview](README.md) · Spec: [layout, part assignment](../spec/modules/layout.md), [score model](../spec/score-model.md)

This step is pure code, without AI. It turns the pages' answers into one
[`Score`](../../backend/app/domain/score/model/score.py).

```mermaid
flowchart TD
    outputs[AI output per page] --> readings[One summary per staff]
    outputs --> pages[Pages with staff ids]
    readings --> mapping[Staves to score lines]
    mapping --> assignment[Lines to parts and voices]
    assignment --> score[Score with part ids]
    pages --> score
    score --> corrected[Fix bars that do not add up]
```

The glue is in [sheet_arrangement.py](../../backend/app/services/reading/arrangement/sheet_arrangement.py). Steps 1
to 3 are [`part_assignment_for_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py); steps 4 to
6 are [`score_from_read_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py). The worker
(`_save_first_score_version` in [worker.py](../../backend/app/services/worker/worker.py)), the page retry
and the evaluation all build scores this way. A page retry only differs in step 3: it keeps the
first reading's assignment and adds the new staves.

| # | In → out | Code |
|---|---|---|
| 1 | page outputs → [`StaffReading`](../../backend/app/domain/parts/model/staff_readings.py) (label, clef, brace of each staff) | [`staff_readings_of_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py), [voiced_staff_readings.py](../../backend/app/llm/transcription/conversion/voiced_staff_readings.py) |
| 2 | readings → [`StaffMapping`](../../backend/app/domain/parts/mapping/staff_mapping.py) | [`staff_mapping_from_readings`](../../backend/app/domain/parts/mapping/staff_mapping.py) |
| 3 | mapping → [`PartAssignment`](../../backend/app/domain/parts/model/part_assignment.py) | [`part_assignment_from_mapping`](../../backend/app/domain/parts/assignment/voice_assignment.py), [`part_assignment_for_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py) |
| 4 | page outputs → [`MultiStaffPage`](../../backend/app/domain/sheet/pages.py), ids numbered by staff | [`converted_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py), [voiced_page_conversion.py](../../backend/app/llm/transcription/conversion/voiced_page_conversion.py) |
| 5 | pages + assignment → `Score`, ids now naming part and voice line | [`assemble_score_from_voiced_pages`](../../backend/app/domain/assembly/voice_assembly.py) |
| 6 | `Score` → corrected `Score` | [`pre_correct_bars`](../../backend/app/domain/review/corrections/automatic/pre_correction.py) |

## Staves to lines (step 2)

A system can leave out a resting singer, so "third staff" does not always mean the same part.
The first system with the most staves sets the lines. Every other system is aligned to them,
scored by label, clef, brace and what the previous system showed. A placement that is only a
guess is remembered and becomes a review issue.

## Lines to parts (step 3)

A shared staff (for example S/A) becomes two parts, or one joint part if the user chose that.
Two players of one instrument (two horns) stay one joint part unless the user splits them.
Staves of one instrument (piano, organ) become one part: those the user joined on the confirm
screen, or else braced staves the survey or a printed label shows to be one instrument.

Who splits, skips and names parts: the confirmed choice, or else the survey. Both become a
`SheetDescription` ([sheet_description.py](../../backend/app/domain/parts/assignment/sheet_description.py)) and are
applied the same way, if they name as many staves as the first system has. Otherwise labels and
braces decide, and a confirmed choice that does not fit is not replaced by the survey. A guess
(the survey) differs from a confirmed choice in that repeated names are numbered, a piano or
other single player's instrument listed twice on one staff counts once, and an unread title,
composer or date leaves the page's own.

A transposing instrument gets its transposition from the key on the staff's label ("Trompete
in B"), or from the key confirmed on the confirm screen
([instrument_transposition.py](../../backend/app/domain/score/instruments/instrument_transposition.py)).

## Pages to score (step 5)

- Each part takes its voices out of every system. On a split staff, a measure with one voice is
  sung by both parts.
- A part that a system leaves out gets a full-measure rest there, marked as implied by the layout.
- [`assemble_part_from_pages`](../../backend/app/domain/assembly/part_assembly.py) joins the pages in order and
  numbers the measures. A tie into a failed page is dropped.
- Slurs and hairpins: the written ends go with their voice line and are paired there
  ([`pair_spanner_ends`](../../backend/app/domain/assembly/spanner_pairing.py)), and directions move to
  their staff in the part. Only a reading with marks has them
  ([`multi_staff_page_from_marked_output`](../../backend/app/llm/transcription/conversion/marked_page_conversion.py)),
  which the app does not use yet.
- A repeat sign or ending holds for all parts: one on any staff of a part is kept, and a part
  that a system leaves out takes over those of the column. Tuplets are on the durations already.
  A double or final bar line is carried the same way; where staves differ, final wins.
- Title, composer and date come from the pages. A confirmed choice then replaces all three, empty
  ones included. Without a choice, the survey replaces only the ones it read
  ([`score_from_read_pages`](../../backend/app/services/reading/arrangement/sheet_arrangement.py)).

## Bars over a line break

A one-part sheet may end a line in the middle of a bar. Before bars are corrected, `join_split_bars` joins two such halves when they stand on two lines, no sign separates them and each voice adds up to exactly one bar.

## Bars that do not add up (step 6)

A voice whose notes and rests do not fill the time signature gets the best-ranked fix applied
before review ([`corrections_to_pre_apply`](../../backend/app/domain/review/rule_checks/rhythm/measure_duration.py),
[`ranked_fixes`](../../backend/app/domain/review/rule_checks/rhythm/duration_fixes.py)). What was read
is kept, so the user can restore it. Bars that may well be right are left alone, such as a short
first bar ([`ScoreLengths`](../../backend/app/domain/review/rule_checks/rhythm/fix_exemptions.py)).

## Saved

One transaction stores score version 1, the part assignment (needed for page retry) and sets the
job to `ready_for_review`. A sheet where every page failed, or with no music, fails the job
instead ([`sheet_readability_of_pages`](../../backend/app/services/reading/transcription/transcription_types.py)).
