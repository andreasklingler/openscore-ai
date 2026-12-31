# 5. Review, decisions and page retry

[Back to the overview](README.md) · Spec: [rule checks](../spec/modules/rule-checks.md), [review](../spec/modules/review.md), [note head check](../spec/modules/note-head-check.md)

## Issues are computed, not stored

```mermaid
flowchart TD
    load[Load score version and decisions] --> checks[Run all checks]
    checks --> hide[Hide decided issues, sort]
    hide --> state[Review state to the browser]
```

Every `GET /api/v1/jobs/{id}/review` calls
[`ReviewService.get_review_state`](../../backend/app/services/review/review_service.py). The last check of
each job is kept in memory ([review_check_cache.py](../../backend/app/services/checking/review_check_cache.py))
and run again only when something it reads changes: the score, an accepted fix, a page, a part
sheet or the AI's answers. Keeping an issue changes none of these. A check that takes more than a
second finishes behind ([background_checks.py](../../backend/app/services/checking/background_checks.py)):
meanwhile the screen gets the new score with the earlier issues of unchanged bars, and asks again
until the check is done. Of the review itself, only score
versions and decisions are stored.

Pointing at a note of the drawn score shows its bar on the scan and why it is coloured
([PointableScore.tsx](../../frontend/src/features/review/PointableScore.tsx)). The places come from
`GET /api/v1/jobs/{id}/note-places`, loaded once per score version and again when the AI answers
([note_places.py](../../backend/app/domain/score/views/note_places.py)).

The user can correct one note or rest through `POST /api/v1/jobs/{id}/note-corrections`
([user_correction.py](../../backend/app/domain/review/corrections/user/user_correction.py)). The request
says what the user saw there, and is refused if the note says something else by now. A correction is
stored like an accepted fix, so a page retry replays it. The AI's changes already in that bar of that
voice are saved with it, and the AI changes nothing there afterwards. Ctrl+Z takes back the user's own last correction
([correction_undo.py](../../backend/app/domain/review/corrections/user/correction_undo.py)), also after a
reload, and Ctrl+Shift+Z or Ctrl+Y makes it again. On the review screen a clicked note box takes keys
([noteEditing.ts](../../frontend/src/features/review/noteEditing.ts)), which are MuseScore's
where it has one: `A` to `G`, arrows (with Ctrl an octave) and `-` `=` `+` for the pitch, `1` to
`7` for the length, `.` for dots, `0` or Delete for a rest, `T` for a tie to the next note, Left
and Right to the neighbouring note, `I` to insert a note after it, Shift+Delete to remove it and
Enter to keep it as read, closing the
issues about it and locking its bar of that voice against the AI. A tick "The sheet is wrong here" keeps what was
written and colours the note teal. Buttons in the box, and MuseScore's keys (Shift+`S`, `N`, `V`, `O`), put articulations on a note
and take them off. A list in the box sets the dynamic at the note, which stands in the bar, not in
a voice: it locks nothing and the history does not list it. A field in the box (Alt+Shift+T) does the
same for the tempo or other words there. Two ticks and an ending field set the repeat signs of the
bar in every part; an undo gives each part back what it had. A field sets the time signature from
the bar on, in every part up to the next one written there; the notes stay, so bars may stop adding up. A list sets the key from the bar on: transposing parts get
it transposed, a key written again at the start of a line changes with it, and notes altered by the old
key take the new one's (their bars then count as corrected by the user). Buttons (and Insert, Ctrl+Delete)
add a bar of rests to every part or remove the note's bar; undo of those works only while nothing else
changed the score. `S`, `<` and `>` put a slur or hairpin
from the note to the next one of its voice (and take it off), Shift with Left or Right moves its
end; these lock and list nothing either. Ctrl+`L` or `L` edits the syllable (in the field, Down and Up move between verses); hyphens (`Ky-`, `-ri-`, `-e`)
join it to its word. The box shows the new reading
at once and saves behind. A new pitch goes to all the notes tied together (they show it once saved);
removing a note unties the note before it, and of a chord only the one note goes. Shift with `A` to `G` adds that note above. Chords keep their
length for now.

| Source of issues | Code |
|---|---|
| Rule checks | [`RuleCheckLayer`](../../backend/app/domain/review/rule_checks/layer/rule_check_layer.py) |
| Note head position on the page image | [`NoteHeadPositionLayer`](../../backend/app/imaging/notes/note_head_check.py) |
| Unmeasurable notes that fit the writer's habits | [`WriterHabitLayer`](../../backend/app/imaging/notes/writer_habit_check.py) |
| Differences to confirmed part sheets | [`PartSheetComparisonLayer`](../../backend/app/domain/part_sheets/reviewing/review_layer.py) |
| Notes a step off their twin passage | [`find_twin_passage_issues`](../../backend/app/domain/review/comparisons/twin_check.py) |
| Failed pages, guessed parts, unused survey | [page_issues.py](../../backend/app/domain/review/corrections/automatic/page_issues.py) |

Words are treated differently from notes ([words.py](../../backend/app/domain/part_sheets/reviewing/words.py)).
A bar of the score without any words takes those of the matched sheet, in the review's rendered
score and in the export; this is not stored. Where both have words and they differ, it is an issue
like any other. The review lists the filled bars, one entry per sheet, under "Handled automatically".

The layers follow the [`ReviewLayer`](../../backend/app/domain/review/model/issues/review_layer.py)
protocol, so a later AI review can be added the same way. Comparing part sheets runs in a worker
thread. It offers a fix only if every voice of the bar still fits it afterwards
([fix_safety.py](../../backend/app/domain/part_sheets/reviewing/fix_safety.py)). Sheet and score need not
cover the same stretch: the surplus bars of the longer one tend to stay at its ends, where a run of
them is one issue. The order comes from
[`open_issues_in_review_order`](../../backend/app/domain/review/model/issues/issue_order.py).

### The rule checks

| Check | Finds |
|---|---|
| [`check_low_confidence`](../../backend/app/domain/review/rule_checks/pitch/low_confidence.py) | what the AI was unsure about |
| [`check_measure_duration`](../../backend/app/domain/review/rule_checks/rhythm/measure_duration.py) | voices that do not fill their bar, and bars corrected before review |
| [`check_tie_target`](../../backend/app/domain/review/rule_checks/pitch/tie_target.py) | ties that lead nowhere or to another pitch |
| [`check_missing_start_signatures`](../../backend/app/domain/review/rule_checks/structure/missing_start_signatures.py) | a first bar without time signature or clef |
| [`check_page_break_signatures`](../../backend/app/domain/review/rule_checks/structure/page_break_signatures.py) | key or clef changing at a page break |
| [`check_extreme_pitch`](../../backend/app/domain/review/rule_checks/pitch/extreme_pitch.py) | notes far off the staff or outside the range of the voice or instrument |
| [`check_part_signatures`](../../backend/app/domain/review/rule_checks/structure/part_signatures.py) | parts that disagree about the time or key signature (transposing parts by the key that sounds) |
| [`check_measure_count`](../../backend/app/domain/review/rule_checks/rhythm/measure_count.py) | another number of bars than the page shows |
| [`check_voice_clef`](../../backend/app/domain/review/rule_checks/pitch/voice_clef.py) | a clef that does not suit the voice |
| [`check_crossing_voices`](../../backend/app/domain/review/rule_checks/pitch/crossing_voices.py) | two voices of one staff that cross for more than a beat |
| [`check_spanner_ends`](../../backend/app/domain/review/rule_checks/structure/spanner_ends.py) | slurs and hairpins that miss an end or run backwards |
| [`check_jump_targets`](../../backend/app/domain/review/rule_checks/structure/jump_targets.py) | a D.C., D.S. or "To Coda" without its segno, coda or Fine |
| [`check_rehearsal_order`](../../backend/app/domain/review/rule_checks/structure/rehearsal_order.py) | rehearsal marks out of order |
| [`check_broken_words`](../../backend/app/domain/review/rule_checks/marks/broken_words.py) | a word with a missing syllable |
| [`check_slurred_syllable`](../../backend/app/domain/review/rule_checks/marks/slurred_syllable.py) | a new syllable inside a slur |
| [`check_odd_dynamic`](../../backend/app/domain/review/rule_checks/marks/odd_dynamic.py) | one dynamic that differs from what all other parts have there |

The cases of these last three are yours alone: the AI is not asked about them, so they cost nothing.

Checks read derived views of the score:
[`effective_signatures`](../../backend/app/domain/score/views/effective_signatures.py) and
[`timed_events`](../../backend/app/domain/score/views/timed_events.py). An issue is a
[`ReviewIssue`](../../backend/app/domain/review/model/issues/review_issue.py) with a stable
[id](../../backend/app/domain/review/model/issues/issue_id.py) built from check, element and finding.

## Colours in the drawn score

The browser colours every open note and bar case, not only the selected one
([doubtMarks.ts](../../frontend/src/features/review/doubtMarks.ts)): the notes of an element case,
and the bar of a measure case. Automatic corrections are orange while "Show automatic
changes" is ticked, which it is at first. See the [workspace spec](../spec/workspace.md#colours).

## Fewer cases

Before sorting, `apply_automatic_corrections` corrects the stored score (also for rendering and export), `without_confirmed_doubts` closes doubts other parts answer (they stay listed), and part sheet lines that differ much become one issue. Handled issues are shown apart with an undo. Rules: [the review spec](../spec/modules/review.md#fewer-cases).

## The AI settles the doubts

Off unless `OPENSCORE_REVIEW_AI_SOLVING_ENABLED=true`. After reading and before the job is ready
for review, the worker runs the checks and the free
[harmony check](../../backend/app/domain/review/harmony/harmony_check.py), then asks the AI about
each doubtful bar ([ai_solving.py](../../backend/app/services/review/ai_solving.py)): all parts of the bar
and its neighbours as text, plus the picture of the bar. Changed bars in which a note now looks wrong are
asked about once more ([second_round.py](../../backend/app/domain/review/ai_solving/second_round.py)).
Every doubt the AI is not sure of stays a case
([choosing.py](../../backend/app/domain/review/ai_solving/choosing.py)). The rest are stored with
the job and applied when the score is shown or exported, never written into the stored score, so
each change can be undone. A change after a harmony finding alone is only made with proof
([proof.py](../../backend/app/domain/review/ai_solving/proof.py)); otherwise it is a case. The answers
are then held against the measured note heads
([measured.py](../../backend/app/domain/review/ai_solving/measured.py)). A change that would make a bar add up less well than before is not
made. A bar the AI can't answer keeps its cases.

### Part sheets matched later

```mermaid
flowchart TD
    match[User matches a sheet to a part] --> wait[Check waits]
    wait --> judge[Worker: AI judges each differing bar]
    judge --> sure{Sure?}
    sure -- yes --> apply[Shown corrected, or closed]
    sure -- no --> ask[Stays a case]
```

[`PartSheetService.choose_part`](../../backend/app/services/part_sheets/part_sheet_service.py) marks the sheet,
and the worker runs [`PartSheetChecker`](../../backend/app/services/part_sheets/part_sheet_checking.py) with
the same [`AiSolver`](../../backend/app/services/review/ai_solving.py). It gets the bar of the score with
the bar of the sheet below it in one picture. The answers are added to the job's resolutions, and
removed again with the sheet or a changed match. The review polls while a check is waiting.

## Checks the user starts

The user selects bars, and limits them to voices if wanted. `POST
/api/v1/jobs/{id}/checks/estimate` says how many of them have a doubt and about what judging them
costs. `POST /api/v1/jobs/{id}/checks` starts it
([selection_checks.py](../../backend/app/services/review/selection_checks.py)): the request
answers at once, and the API process asks the AI bar by bar with the same `AiSolver`. One check per
job; `GET /api/v1/jobs/{id}/checks` gives its progress, and it can be cancelled. The progress is
kept in memory only, so a restart of the app forgets it; the proposals made until then stay.

With `sheet_source_number` in the request the same two routes compare the selected bars with that
part sheet ([bars_to_judge.py](../../backend/app/services/review/bars_to_judge.py)): the bars asked
about are those whose notes or rests differ from the sheet, and the AI sees both pictures. Notes
missing on one side are not judged.

With `fact` in the request the user tells the AI something about the bars: that the voices sing
in unison, that the bars repeat others, the key, or anything else. Every note of the selected
voices in the selected bars is then asked about, with the fact and, for repeated bars, what was
read there ([told_v1.md](../../backend/app/llm/prompts/review/told_v1.md)). Only pitches can
change this way. As with every doubt that no review issue stands behind, a change the AI is sure
of or thinks likely becomes a proposal, and one it is unsure of is dropped.

Nothing in the score changes by itself. Every bar of a voice the AI would change becomes a proposal
([proposal.py](../../backend/app/domain/proposals/proposal.py)), with what it says before and after.
Accepting it ([proposal_review.py](../../backend/app/services/review/proposal_review.py)) saves a
new version as the user's own correction, which locks the bar and can be undone. A rejected change
is not proposed again. A proposal whose bar changed meanwhile is dropped: it is no longer offered. Every AI call of a check is
recorded with the job's resolutions.

## Decisions

```mermaid
flowchart TD
    post[Accept or keep] --> again[Run checks on the seen version]
    again --> kind{Accept?}
    kind -- yes --> apply[Apply fix, save next version]
    kind -- no --> keep[Save decision only]
```

[`ReviewService.decide_issue`](../../backend/app/services/review/review_service.py):

1. The browser sends the issue id and the score version it showed. An old version is refused.
2. The server finds the issue again by running the checks, so it applies its own fix, never
   one sent by the browser.
3. An accept applies the [edits](../../backend/app/domain/review/model/edits/score_edit.py) with
   [`apply_suggested_fix`](../../backend/app/domain/review/handling/apply_fix.py), giving a new immutable
   `Score`. Decision and new version are saved in one transaction.
4. After an accept the new version is checked. A keep changes nothing in the score, so the
   answer is the issues of step 2 without the kept one.

There is no finishing: a read job stays `ready_for_review`, open issues leave the score as it is,
and it can be downloaded at any time.

## Page retry

```mermaid
flowchart TD
    queue[API queues the failed page] --> read[Worker reads that page]
    read --> assemble[Assemble the whole sheet again]
    assemble --> known[Apply metadata, fix bars]
    known --> replay[Replay accepted fixes]
    replay --> save[Save next version]
```

- [`ReviewService.queue_page_retry`](../../backend/app/services/review/review_service.py) sets the job
  to `retrying_page`. It refuses once a scan was added to the score: the retry assembles the
  PDF's own pages only, so the added bars would be lost.
- [`PageRetryRunner`](../../backend/app/services/worker/page_retry.py) reads only that page, with its
  own budget of 330,000 tokens. The other pages come from their stored answers, so they are free.
- [`extended_part_assignment`](../../backend/app/domain/parts/assignment/part_assignment_extension.py) keeps the
  parts of the first reading and only adds the new staves.
- [`replay_keeping_decided_bars`](../../backend/app/domain/review/corrections/automatic/pre_correction.py) applies
  accepted fixes again ([replay.py](../../backend/app/domain/review/handling/replay.py)). Decisions that
  no longer fit are deleted.
- If anything goes wrong, only the page fails; score and decisions stay.

## History

The review screen shows it on the History tab of the side panel, loaded once opened
([HistoryList.tsx](../../frontend/src/features/history/HistoryList.tsx)). `GET
/api/v1/jobs/{id}/history` answers with the changes among the last 50 saved versions, newest first:
who made each (the user, an accepted fix, an undo, a page read again, or unknown for old ones) and
what every changed bar of a voice said before and after. It is worked out from the saved score
versions ([entries.py](../../backend/app/domain/history/entries.py)); a version records its cause
where the review's records do not. A change of the user's also carries what the AI had changed in
that bar before. What the app changes while showing the score (the AI's changes, key slips) is one
more entry on top, author `automatic`, numbered like the next version so that "Put back" returns a
bar to the latest saved one. That put back also records what the bar showed, so the list can tell
it. Words from part sheets are not listed.

"Put back" in the list sends `POST /api/v1/jobs/{id}/history/put-back`.
[put_back.py](../../backend/app/domain/review/corrections/user/put_back.py) makes that bar of the voice
what it was before the change and records it as a correction of the user, so it locks the bar and
undo takes it back.
