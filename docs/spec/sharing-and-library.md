# Listening, voice sheets and library

[Back to overview](README.md)

Eight features that build on the stored score. Andreas approved them on 30 December 2026, to be
built in the order below. None of them changes how sheets are read, and only reading several
pieces (now or overnight) makes AI calls. As in the [workspace](workspace.md#nothing-blocks-the-user),
nothing blocks the user: playing, making sheets and tracks and adding files run in the background,
each from the score as it was at the click.

| Order | Feature | Needs |
|---|---|---|
| 1 | Listen while you check | nothing |
| 2 | A sheet for every singer or player | nothing |
| 3 | Transpose | nothing |
| 4 | Practice tracks | the listening sound |
| 5 | Library | nothing |
| 6 | Several pieces at once, overnight | a small paid test |
| 7 | Quick check on a phone | a private connection to the PC (to be agreed) |
| 8 | Learn from corrections | real corrections |

The piece screen gets **Listen** and a bigger **Download**; the start page becomes the library.

## Listen while you check

- A player bar under the score: play or stop (Space, as in MuseScore), all voices or one voice
  louder than the others, speed 50 to 125 %.
- Playing starts at the selected note (its first playing), else at the top. Sounding notes are marked in the accent
  colour (not magenta, which means doubt) and the score scrolls along.
- A switch shows the scan of the current bar. The note box gets **Play this bar**, and a changed
  pitch sounds the new note.
- What sounds when is decided by the server with the rules of the MIDI export
  (`GET /api/v1/jobs/{id}/playback`): repeats, endings and jumps played out, ties joined,
  dynamics and hairpins heard, transposing parts at concert pitch, one tempo for the piece. As in
  the MIDI file, a bar lasts as long as its time signature, so an upbeat is followed by a gap; if
  that disturbs, it is changed for both.
- The browser makes the sound with a simple soft tone. No new package.
- An edit made while playing is heard from the next start.

## A sheet for every singer or player

- **Download** opens one panel with Score, Voice sheets and Practice tracks.
- One A4 PDF per chosen voice, together in one ZIP. Title, composer, voice name, bar numbers,
  words, dynamics and tempo words are on each sheet.
- Long rests are combined into one bar with a number; pages turn at a rest where possible.
- Sopranos and altos on a shared staff get their own sheets, or one together if ticked.
- Sheets print in black. The panel warns while a chosen voice has doubtful notes.

## Transpose

- The whole piece up or down. The panel shows the old and new key and warns when a voice leaves
  its usual range.
- One part written for another instrument, such as a trumpet line for clarinet in B: it sounds
  the same, with the right written notes and clef.
- It applies to what is downloaded or played. The stored score stays as the sheet has it.

## Practice tracks

- One MP3 per voice: that voice loud and the others quiet, or that voice alone. Chosen speed,
  optional count-in bar, all files in one ZIP.
- Made in the browser with the listening sound. Needs one free MP3 package.

## Library

- The start page keeps upload, progress and delete from [visual design](visual-design.md) and
  adds one search box for title, composer, first words and file name; filters for
  voices (such as SATB), the user's own tags and whether coloured notes are left.
  Where the two pages differ on the start page, this one wins once the library is built.
- Title and composer come from the sheet, first words from the lyrics; all can be changed.
- Each piece can be played and downloaded from the list.

## Several pieces at once

- **Add several** takes many PDFs or a folder. The app suggests which files belong to one piece
  and which are part sheets, from file names and the small first look at each sheet (an AI call,
  made under the spending limit set before it); the user confirms one list with all pieces and their parts, sees the
  expected total cost of reading.
- **Read now**, or **Read overnight**: the provider's delayed answers, about 40 % cheaper, aimed
  to finish within 8 hours. The PC stays on. To try first: whether a delayed answer can still be
  fetched after the PC has slept.

## Quick check on a phone

- One card per doubtful place: the scan cut-out, what was read, and Right, one step up, one step
  down, Later, and a button to hear the bar.
- The answers do what they do on the computer: Right is the workspace's "It is right", a step up
  or down is the edit of the Up and Down keys. Both lock that bar of that voice and can be undone.
  Later changes nothing.
- How the phone reaches the PC is agreed before this is built. Proposed: Tailscale.

## Learn from corrections

- A piece has an optional writer (whose handwriting). The app counts what is corrected per
  writer, such as D below the staff read one step too high.
- After three corrections of one kind, such notes in that writer's new pieces are checked with
  the free note-head measurement. Unlike the general [note-head check](modules/note-head-check.md),
  a note that cannot be measured is shown too. They form one group that can be switched off.
- It never changes a note by itself.
