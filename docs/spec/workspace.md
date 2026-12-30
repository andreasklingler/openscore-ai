# Workspace per piece

This spec replaces the one-way review (upload, review, finish) with a workspace for each piece.
It is built in steps; Andreas approved all of them on 29 December 2026. Where it differs from
[the review module](modules/review.md), this page wins for what is already built.

## The idea

A piece has its scans, one current score and a history. Doubtful notes are coloured in the score,
pointing at a note shows it on the scan, and the user corrects it there. Scans can be added at any
time. There is no end: the score can be downloaded whenever the user likes.

## Nothing blocks the user

Anything that can take longer than 1 second runs in the background, and the user keeps working.
A click shows a reaction within 0.1 s. No spinner covers the score, and no note or button is
disabled because something else is running.

| Action | Seen at once | Runs behind | On failure |
|---|---|---|---|
| Open a piece | the last saved score, editable, within 1 s | newest version, colours, page pictures | saved copy stays, marked as possibly out of date |
| Point at a note | the note box | the scan cut-out, if its page is not loaded yet | grey box with Retry; controls still work |
| Change a note | the new note | saving, then checking the bar | "not saved"; kept in the browser and sent again |
| Undo, redo | the old note | saving, checking | as for a change |
| Upload a scan | a card with progress | upload and reading, page by page | the page is marked failed, others continue |
| Start an AI check | a progress line with Cancel | the AI calls | finished bars stay, the rest is marked not checked |
| Download | "Preparing…" on the button | making the file as the score was at the click | message with Retry |

Not built yet (possible follow-ups): undo, redo, Shift+Delete and `I` show their result only after the
server has answered, not at once.

If background work returns a result for a bar the user changed meanwhile, the user's change wins.

Tests enforce this: a list of all actions, a test where every background job is held forever (each
action still shows its reaction and another note stays editable), and a timing test on a large
made-up score (7 parts, 90 bars).

## Who wins

1. The user's edit or "It is right". It locks that bar of that voice.
2. A newer score scan added as a better version.
3. The AI when sure (changes notes in place only) and the app's fixed rules.
4. The first reading.

A lower source never overwrites a higher one.

## Colours

| Look | Meaning |
|---|---|
| Magenta note | the app or the AI is unsure |
| Magenta bar background | something about the whole bar, such as missing beats |
| Teal note | read correctly, but the sheet itself is probably wrong |
| Orange note | changed automatically; shown while "Show automatic changes" is ticked, which it is at first |
| Grey bar | page not read yet or failed |

There is no limit on the number of coloured places. N and P jump between them.

## Pointing and correcting

Pointing at a note for 0.3 s opens the note box: the scan of that bar with the note marked, and why
it is coloured. A click keeps the box open. The box floats beside the note and never covers the
note or its bar. A box kept open holds the edit controls, takes the window's height beside the bar
and scrolls if they do not fit.

The keys are MuseScore's ([handbook](https://handbook.musescore.org/basics/default-keyboard-shortcuts)).
They work on a pinned note box and go before the review shortcuts, so there `A` enters the note A.

| Key | Effect |
|---|---|
| `A` to `G` | this step, in the nearest octave; turns a rest into a note |
| Shift+`A` to `G` | add that note above, making a chord |
| Up, Down | one staff step; the accidental follows the key and the bar |
| Ctrl+Up, Ctrl+Down | one octave, keeping the accidental |
| `-`, `=`, `+` | flat, natural, sharp |
| `1` to `7` | 64th to whole (`5` is a quarter) |
| `.` | dot: none, one, two |
| `0`, Delete | the note becomes a rest; one note of a chord just goes |
| `T` | tie to the next note; tied notes change pitch together |
| Left, Right | the previous or next note of the voice (a chord's notes one by one) |
| Ctrl+`L`, `L` | edit the syllable; in its field Down and Up go to the next and previous verse |
| Shift+`S`, `N`, `V`, `O` | staccato, tenuto, accent, marcato, on or off |
| `S`, `<`, `>` | slur, crescendo, diminuendo from the note to the next one, on or off |
| Shift+Left, Shift+Right | move their end a note earlier or later |
| list in the box | dynamic at the note (`ppp` to `fff`, `sf`, `sfz`, `fp`), or none |
| Alt+Shift+`T`, or the field in the box | tempo or other words at the note; emptied, they go. MuseScore's Ctrl+`T` for staff text opens a browser tab, so the one field serves both |
| ticks and a field in the box | repeat signs at the note's bar, and its ending (`1` or `2, 3`), in every part; no key, as MuseScore has none by default |
| field in the box | time signature from the note's bar on (`3/4`), in every part, up to the next one written there; a better scan that drops that bar drops it; no key, as MuseScore sets it from a palette |
| list in the box | key from the note's bar on, up to the next other key written there, in every part (transposing parts get it transposed; refused if one would need more than seven signs); a page added into those bars later keeps its notes as read; a wrongly read key the app had corrected on any page is stored as the user's with the change (locked, no longer listed; undo brings it back); the notes follow the new key (also a natural that cancelled the old one), unlike MuseScore, which keeps their sound; tied notes reaching past the change keep their pitch; those bars are then locked against the AI; a better scan that drops one of them drops the whole change |
| Insert, button | a bar of rests before the note's bar (the button also adds one after), in every part |
| Ctrl+Delete, button | remove the note's bar in every part; its printed signs, last clef, repeat bar lines and jump signs (segno, coda, Fine, D.C./D.S.) stay with its neighbours; undo only while nothing else has changed the score since; a better scan may drop or move an added bar |
| Enter | it is right |
| Ctrl+Z, Ctrl+Shift+Z or Ctrl+Y | undo, redo |
| `I` | insert a note after this one (not in MuseScore) |
| Shift+Delete | take the note or rest out of the bar, or one note out of its chord (not in MuseScore) |

A new pitch of a tied note goes to all the notes tied with it. Removing a note also removes the tie
into it; a slur at a removed chord note moves to a note that stays.

A bar that no longer adds up is allowed; it turns magenta and downloads as it is. A dynamic, words, repeat sign, time signature, slur or hairpin locks no notes against the AI, undo takes it
back, and the history does not list it. The pinned box has a button per articulation; a rest
takes only a fermata. A tick
"The sheet is wrong here" marks a correction of the sheet's own mistake and keeps what was written.

## History

Every change is kept with before and after. Undo takes back the user's own last change, also after
a reload. The history list can put back a single bar of one voice: it becomes what the list shows
as "before", counts as a change of the user (so the bar is locked against the AI) and can be
undone. It is not redone; putting back the undo's entry does that. An issue you had accepted a fix
for stays settled when you put its bar back.

The history is worked out from the score versions, which are all kept; a version records its
cause only where the review's records do not say it for good. What the app changes while showing
the score (the AI's, key slips) is listed first, as one entry without a time, worked out against
the latest version; putting back a bar of it keeps the bar as read and is listed like any put back
(an undone one of these leaves no entry). Words filled in from part sheets are not listed.

## Adding a scan

A scan is a PDF, a JPG or a PNG, up to 50 MB and 50 pages. A picture counts as one page. This
brings photos forward from `roadmap/v6-photos-and-ai-review.md` for added scans; a piece is still
started with a PDF.

## Where an added scan belongs

Each page gets a suggestion. A bar is the same music if at least 6 in 10 notes and rests match.
A page is a better version if at least 6 in 10 of its bars match somewhere in the score (it may
run past the last bar). Otherwise it holds further bars, placed by the printed bar number, else
after the page before, else at the end. A scan with all parts maps them in score order. A
one-part scan is matched to the one part it shares the most pitches with. A tie, as with unison
voices, or any other part count is "not sure" and left to the user.

## Adding and removing a scan

A page's bars replace old bars one for one; further bars are added, and old bars the page lacks
go. A voice the user corrected stays, also in such a bar. A replaced bar keeps its signatures,
signs and words above the staff. Removing a scan restores what is still as the scan left it, so
later changes stay. Added bars keep their words above the staff.

Dynamics and words the user set stand in the bar, so a better version keeps them. Not built yet:
keeping them when the scan's page lacks that bar and the bar goes, and keeping a slur or hairpin
the user added on a voice whose notes the scan replaces. Removing the scan brings both back.

Only the scan added last can be removed, so an earlier one cannot come back with a later one's
removal. Reading a failed page of the PDF again after a scan was added is not built yet; adding a
scan of that page is the way round.

## Steps

1. Coloured notes and bars, the scan on pointing, no limit of five cases.
2. Direct correction of notes, with undo of the user's own changes.

Later, in this order: one history, the piece screen, check and compare on a selection,
telling the AI facts, adding scans to a piece, reading bars again.
