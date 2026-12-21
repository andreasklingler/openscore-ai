# Assumptions to test

[Back to roadmap](README.md)

The roadmap rests on guesses about what AI models and our checks can do. Each
one is tested on the evaluation set as early as possible, ideally before the
version that needs it starts. If a test fails, the fallback below changes the
plan, and this page and the version pages are updated first.

| # | Assumption | Test | If wrong | Needed by |
|---|---|---|---|---|
| A1 | The main model reads a whole dense page well enough for most pages | compare accuracy per page vs per system crop on the same sheets | read per system by default; whole page only for simple pages | v2 |
| A2 | Staff lines can be found by image analysis, without AI, because manuscript paper has printed staff lines | run a staff-line detector on the evaluation pages and compare with hand-marked staves | let the AI find the layout, at the cost of one more call per page | v2 |
| A3 | Which staff belongs to which part can be inferred from the first system's labels, braces, clefs and key signatures, and carried from system to system | evaluation pages where parts drop out of systems | ask the user to confirm the part mapping of each page before reading | v2 |
| A4 | AI boxes are precise enough that notes sounding together line up horizontally | measure box positions against hand-marked ones; count false alarms of the alignment check | use the check only as a weak signal (lower severity), or measure positions by image analysis | v2 |
| A5 | The model separates two voices on one staff by stem direction | per-voice accuracy on sheets with shared staves | read each voice in its own call with an instruction to follow one stem direction | v3 |
| A6 | The model reports written pitch on transposing staves, and we transpose in code | accuracy on transposing parts against an answer key in written pitch | state the instrument and its transposition in the prompt per staff group | v3 |
| A7 | Hand-written German lyrics (cursive) are readable and syllables land on the right notes | syllable accuracy and alignment rate on texted sheets | the user types or pastes the text once; we only align it to the notes | v4 |
| A8 | Where two readings of the same region (escalation or [double reading](pipeline.md#escalation-ladder)) differ, there is a real error | share of differences that are real errors, and share of errors found this way | drop double reading; rely on checkpoints and confidence | v2 |
| A9 | Part sheets can be aligned with the score by measure count, with rehearsal marks and multi-measure rests as anchors | alignment success on pairs of score and part | the user marks the first measure of each part sheet page | v5 |
| A10 | A phone scanner app gives pages as good as a flatbed scan | accuracy on the same sheet scanned both ways | build our own page finding and flattening in page preparation | v6 |
| A11 | Ink colour is enough to tell added marks (red) from the original (blue) | colour separation on sheets with two inks | the AI tags each element with its ink colour | v6 |
| A12 | Tokens per page stay within a bound (to be agreed, enforced by the existing `SheetBudget`) with the escalation ladder | tokens per page on the evaluation set, per escalation step | cheaper main model for the first pass; fewer escalation steps | every version |
| A13 | The score model takes every new feature as an additive change | each version's model spec is reviewed against the rule | a score format version bump with a named upgrade function | every version |
| A14 | Where a part sheet and the score differ, at least one reading is wrong, and most remaining errors show up this way | share of disagreements that are real errors, and share of the score's errors found | use part sheets only to raise confidence where they agree | v5 |

## How tests run

- The [evaluation runner](../modules/evaluation.md) gains one option per
  assumption where it needs one, such as "read per system" (A1) or "double
  reading" (A8), so both ways run on the same sheets and are compared by the
  same numbers.
- Each test result is written down in this page's table (a "Result" column
  is added once the first result exists), with the date and the evaluation
  report it comes from.
- Tests that need an answer key for a new kind of sheet (several parts,
  lyrics) wait for that answer key. Making answer keys by hand in MuseScore is
  the main cost of each version, so a few short sheets per version are
  enough.
