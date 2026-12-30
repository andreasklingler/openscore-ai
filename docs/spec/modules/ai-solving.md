# AI solving of review cases

[Back to the spec](../README.md) · Input: the [rule checks](rule-checks.md), the other review
checks and the [harmony check](harmony-check.md)

Added by Andreas on 2026-12-23: the review of a three-page piece for choir and instruments
should leave at most 3 to 5 cases. On 2026-12-24 he dropped the fixed limit as too crude: every
doubt the app cannot settle stays visible.

```mermaid
flowchart LR
    read[Reading] --> checks[Checks and harmony check]
    checks --> ask[AI judges each doubtful bar]
    ask --> few[Unsure ones stay cases]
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
- **Cases.** Every doubt of a check that is not `sure` stays with the user; there is no limit on their
  number (Andreas, 2026-12-24). The AI's choice is offered first.
- **Settled.** A change is applied on top of the stored score (review, export) with an entry that
  undoes it. "As read" closes the case and keeps its fixes on offer. Both are marked unsure
  when the AI was.
- A doubt only the harmony check raised changes the score only with proof: the AI is `sure`,
  the new pitch is at most a third from the read one, and another part sounds it, in any octave,
  at the same moment in the score as read. Otherwise the
  change is offered as a case (`ai_suggestion`). One the AI is `unsure` of is dropped
  (Andreas, 2026-12-30).
- **Against the page** (Andreas, 2026-12-30), after reading and after a part sheet check, not in
  a check the user started. The note heads are measured in code. Where the measured pitch is
  at most a third from the read one and heard in another part, and the AI's is not heard, the
  measured one is taken and the note is orange until the user decides on it. Only pitch doubts
  can be overruled this way. With the note head check off, or for a change of a duration or a
  tie, a sheet difference always stays a case.
  A part sheet changes a score note silently only if the measurement says the same; otherwise
  the difference stays a case.
- A `twin_passage` doubt is not put to the AI; it stays with the user.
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
- Only a `sure` answer is applied or closes the difference. Anything else stays a case. If score
  and sheet clearly print different notes, the AI answers `unsure`.
- A judged difference is not grouped into a line issue. Its change comes before earlier changes
  of the same note.
- Removing the sheet or changing its part forgets what was settled with it. A check that ends
  after its sheet or job was removed, or the sheet was matched anew, is dropped. Each check may use one sheet's token limit.
