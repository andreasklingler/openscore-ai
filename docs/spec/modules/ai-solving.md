# AI solving of review cases

[Back to the spec](../README.md) · Input: the [rule checks](rule-checks.md), the other review
checks and the [harmony check](harmony-check.md)

Added by Andreas on 2026-12-23: the review of a three-page piece for choir and instruments
should leave at most 3 to 5 cases.

```mermaid
flowchart LR
    read[Reading] --> checks[Checks and harmony check]
    checks --> ask[AI judges each doubtful bar]
    ask --> few[At most 5 cases]
    ask --> settled[The rest settled, undoable]
```

- Off by default (`OPENSCORE_REVIEW_AI_SOLVING_ENABLED`), because it costs tokens and time. It
  uses the reading model, low reasoning effort by default, and the sheet's token budget.
- One call per bar with doubts: the written notes of all parts in the bar and its neighbours,
  the doubts with their fixes and the notes one step off, and the picture of the bar.
- For each doubt the AI answers: as read, one of the offered fixes, or another written pitch,
  with `sure`, `likely` or `unsure`. It cannot report anything else or invent other changes.
- The AI only changes notes in place (another reading, a removed tie). A doubt with a fix that
  adds or removes notes, or reaches into another bar, is not judged and stays a case.
- One note or chord is changed once; a suggestion that would take a change back is not shown.
- Only doubts about one note, rest or bar are judged. Page problems and findings about a whole
  part or score stay cases.
- **Cases.** Among doubts that are not `sure`, the least certain ones stay with the user, up to
  `OPENSCORE_REVIEW_AI_MAX_CASES` (5), cases the AI did not judge included. The AI's choice is
  offered first.
- **Settled.** A change is applied on top of the stored score (review, export) with an entry that
  undoes it. "As read" closes the case and keeps its fixes on offer. Both are marked unsure
  when the AI was.
- A doubt only the harmony check raised never becomes a case: its change is applied unless the
  AI is unsure.
- A change that would make a bar add up less well than before, or too long, is not made; its
  case stays.
- A failed call leaves that bar's cases as they are. A page read again later is not solved.
- **Second round** (Andreas, 2026-12-24). After the first answers, the harmony check runs on the
  changed score. Changed bars with a note that now looks wrong are asked about once more, also
  after a part sheet check. A second answer counts only when it is `sure`: it replaces a change that
  was made, or changes a note that was not. What is left to the user stays as it is. There is no
  third round.

## Part sheets

Added by Andreas on 2026-12-24: where the AI is sure, do not tell me again; show me only what it
is really unsure about. So a part sheet may now correct the score, through the AI.

- Matching a part sheet to a part (also changing the match) asks for a check, if solving is on.
  The worker runs it after reading part sheets; the review says that it is running.
- The differences in notes and rests of that sheet are judged bar by bar. The AI sees the bar of
  the score and the bar of the sheet, one above the other. Only differences whose reading fits in
  place are judged: not added or removed notes, missing bars or words.
- What the user decided stays: a kept note or line is not judged, also when decided while the
  check ran, and an undone correction is not made again.
- Only a `sure` answer is applied or closes the difference. Anything else stays a case, within
  the case limit. If score and sheet clearly print different notes, the AI answers `unsure`.
- A judged difference is not grouped into a line issue. Its change comes before earlier changes
  of the same note.
- Removing the sheet or changing its part forgets what was settled with it. A check that ends
  after the review was finished is dropped. Each check may use one sheet's token limit.
- **Case limit.** The review asks at most `OPENSCORE_REVIEW_AI_MAX_CASES` times, also for issues
  the AI never judged, such as missed notes a part sheet shows. Every decision
  counts. Unsure ones are asked first, then bars that do not add up, part sheet differences in
  notes, other doubts, and sung words last. The rest are left as read and listed with what the
  app handled, fixes included. Only a missing page is always a case, even over the limit.
