# Module: export

[Back to export stage](../stages/6-export.md) · [Back to overview](../README.md)

How a `Score` becomes a MusicXML, MIDI or PDF file. The same MusicXML feeds the
[review screen](review.md).

## Parts and where they live

```mermaid
flowchart TD
    route[Export route<br/>api/]
    service[Export service<br/>services/]
    export[music21 export<br/>exporters/musicxml/music21_export.py]

    pdf[PDF export<br/>exporters/pdf/pdf_export.py]

    route --> service --> export
    service --> pdf
```

- The music21 adapter, `music21_export.py` with `music21_notes.py` for the
  notes and `music21_marks.py` for the marks, is the only app code that imports music21 (the
  [evaluation](evaluation.md)'s answer-key reader is the one other). Its public
  functions take our types and return bytes, so no music21 object leaves it:
  - `musicxml_from_score(score) -> bytes`
  - `midi_from_score(score, settings) -> bytes`
- Its suppressions are pyright comments that name the rules
  (`reportMissingTypeStubs`, `reportUnknownMemberType`, ...) and say why.
- Everything that needs no music21 is decided in typed modules next to it, in
  `exporters/`: the signatures in force with defaults filled in, and which
  of them change and are written at each measure (`signatures_for_export.py`), tie starts and stops (`tie_marks.py`), the notes
  as they sound for MIDI (`sounding_notes.py`) and the tracks they go to
  (`midi_tracks.py`), the title, composer and date printed above the music
  (`title_credits.py`), each instrument's name and sound
  (`instrument_sounds.py`), the written-id check
  (`element_id_check.py`) and `MidiSettings` (`midi_settings.py`).
- Files are made on demand and not stored; making them is fast.
- A part has as many staves as the highest `staff_number` of its voices and
  printed clefs (`part_staves.py`). A choir line has one; a piano or organ part
  has two or three. Several staves are written as music21 `PartStaff`s under a
  brace, which become one MusicXML part with `<staves>` and a clef per staff.
  The measure's `id` is written once, from the top staff. A staff with nothing
  read in a measure gets a hidden rest without an id.
- Two voices on one staff (a joint S/A part, or two voices of a keyboard staff)
  are two MusicXML voices. Stem directions are not written: the renderer points
  the first voice's stems up and the second's down.
- MusicXML voice numbers are only labels: where a part has several staves,
  music21 renumbers them, unique within each measure, so one voice line may
  get another number from measure to measure. Notes, staves, ids and ties are
  unaffected, and MIDI tracks keep our voice numbers.

## Mapping rules

| Our model | In the file |
|---|---|
| `element_id` | MusicXML `id` attribute on notes, rests and measures ([confirmed by a spike](review.md#element-ids-in-the-drawing)). `Score` already rejects duplicate ids; the exporter checks its written file: every measure, note and rest id appears exactly once, because music21 silently drops ids and neither music21 nor Verovio notices duplicates |
| printed signatures | the first measure always gets the signatures in force, or defaults if none: treble clef (bass clef on a part's lower staves), 4/4, C major. Later measures get a signature only where the one in force changes; a clef or key printed again at the start of a system is not written again |
| written `Pitch` | pitch with accidentals shown as music21 decides from the key |
| `Part.transposition` | `transpose` (`diatonic`, `chromatic`) in the first measure; notes and keys stay as written. MIDI plays the concert pitch |
| `tied_to_next` | tie start on this note, tie stop on the next (`continue` on a note in the middle of a chain). Only a tie into a note of the same pitch is written; a tie into a rest, another pitch or nothing is left out and reported by rule checks |
| full-measure rest | a whole-bar rest (`measure="yes"`) |
| `Note.articulations` | `articulations` (marcato as `strong-accent`), `fermata` upright; a chord gets the marks of all its notes, each once |
| `Rest.has_fermata` | `fermata` upright on the rest |
| `Measure.directions` | `dynamics`, `words` (above the staff), `rehearsal` and a clef at the offset, on their staff |
| `Measure.closing_bar_line` | right `barline` with style `light-light` (double) or `light-heavy` (final); a repeat sign takes its place |
| `Measure.jump_marks` | segno and coda signs at the start of the measure; "To Coda", "Fine", "D.C." and "D.S." as words above its end. MIDI takes each D.C. or D.S. once, then plays without repeats; "To Coda" is not followed after "al Fine", and "Fine" does not stop after "al Coda" |
| `Measure.repeat_marks` | repeat bar lines and `ending` brackets. MIDI plays them out in the same order for all parts; a tie does not lead across a jump. Dynamics keep their written order, so one inside a first ending still holds in the second. |
| `Part.spanners` | `slur` and `wedge` between the written notes; a spanner with an end that is not written (removed by a bar correction) is left out |
| `Part` | one MusicXML part, in score order |
| `Part.name` | part name; also the name of its MIDI track |
| `Part.instrument` | `score-instrument` with the instrument's English name and `midi-instrument` with its General MIDI program (none for percussion, which has no program); nothing for voices, unknown parts and `other` |
| `Score.title`, `composer` | work title and creator; always set (empty if unknown), otherwise music21 adds "Music21 Fragment" |
| `Score.date_text` | `miscellaneous-field` named `date-text` in `identification`, exactly as on the sheet (MusicXML has no date element, and music21's own date field rewrites "1891" to "1891/--/--"); left out if unknown |
| `title`, `composer`, `date_text` as printed text | one `credit` each on page 1, only if known: title centred on top, composer on the right, date below the composer. All three, because some programs print only the credits once a file has any. Positions assume an A4 page |

### Loudness in MIDI

Dynamics and hairpins set the MIDI velocity of each note (`exporters/sound/loudness.py`);
a part without them plays at 90, the level of `mf`, as before.

| Mark | Velocity |
|---|---|
| ppp, pp, p, mp, mf, f, ff, fff | 20, 35, 50, 70, 90, 105, 115, 125, holding until the next one |
| sf, sfz | 115, on the notes starting there only |
| fp | 105 there, then 50 |
| crescendo, diminuendo | rises or falls to a dynamic in that direction written within a whole note after its end, else one step, and stays there. A dynamic written inside it ends it there |

Articulations don't change the sound.

MIDI settings (`MidiSettings`, from config `OPENSCORE_MIDI_TEMPO` and
`OPENSCORE_MIDI_PROGRAM`): tempo 100 quarter notes per minute (v1 has no tempo
marks) and a piano sound (General MIDI program 0). Ties become one long note.
A part with an `instrument` plays with that instrument's General MIDI program
instead (`instrument_sounds.py`: a clarinet part as a clarinet); voices and
parts of unknown kind keep the configured sound, as do percussion and `other`,
for which General MIDI has no program.
Each voice line is one track, named after its part (`Alto`), or
`Alto, voice 2` where the part has several voice lines. A measure starts where
the earlier measures end by their time signature in force (4/4 before the
first one), so parts with the same time signatures line up by measure index
even where a measure was read with too few notes.
Where a time signature was read in one part but not in another, the parts
drift apart until it is fixed in the review; the cross-part checks
will flag that (planned in [WP48](../roadmap/v2-work-packages.md#packages)).

Each of the first 15 tracks has its own MIDI channel (1 to 16 without 10,
percussion), so the end of a note in one part does not cut off the same pitch
in another. From the 16th track on the channels repeat, and this can happen.

## PDF

`pdf_from_musicxml(musicxml) -> bytes` in `pdf_export.py`, the only app module
that imports Verovio and Typst. The export service hands it the output of
`musicxml_for_engraving_from_score`: the MusicXML download's content, with
title, composer and date wrapped into lines and composer and date below the
title, because Verovio would let long texts overlap or leave the page.

- Verovio, the engraver the review screen uses, draws each page as SVG on A4.
  A system taller than the page (very many parts) is drawn smaller, not cut off.
- Typst puts the drawings into one vector PDF with its own embedded serif font,
  which covers umlauts and central European letters. No system library or font
  is needed, on Linux or Windows.
- Notes and rests of a [pre-corrected bar](rule-checks.md#pre-correction) the
  user has not decided on are drawn in orange. A decision, Keep included,
  removes the colour. The MusicXML and MIDI downloads are not marked.
- The PDF shows what the score holds: title, composer, date, part names, notes
  and rests, the marks, and the words under their notes.
  Letters the font lacks (e.g. Chinese or Japanese) print as empty boxes.
- The two packages add about 100 MB to the backend image.

## API

`GET /api/v1/jobs/{job_id}/export/{export_format}`

- `export_format`: StrEnum `musicxml`, `midi` or `pdf`.
- Needs job state `ready_for_review`, else 409
  `job_state_conflict`. Downloading does not finish the review (Andreas,
  2026-12-23); open issues are exported as transcribed. Not while a page is read
  again, because the score is about to change.
- Uses the job's last score version. File name from the upload's name, made
  safe (letters, digits, `-`, `_` only), e.g. `choir-piece.musicxml`.
- A title or composer changed in the library replaces the sheet's in every
  downloaded file.
- File response with an explicit `response_class`.

## Tests

- Synthetic scores only (no real sheets in the repo).
- Files are read back with music21 by a test helper; like the adapter it has
  a documented pyright suppression. The rule that only the adapter
  imports music21 is about app code.
- Round trip: `musicxml_from_score`, read back with music21, compare pitches,
  durations, ties and signatures.
- Every element id appears exactly once in the written MusicXML; the id check
  rejects a file with a missing or repeated id.
- Staves and voices: a part over two or three staves is one MusicXML part with
  each note on its staff and a clef per staff; two voices on a staff keep their
  notes and ties.
- Several parts: each part keeps its own notes and ids, and MIDI tracks carry
  the part names and their own channels.
- Title, composer and date are in the credits, and the date is written
  unchanged.
- MIDI: read back the note list and compare pitches and lengths.
- PDF: several A4 pages with nothing drawn up to the page edge, the texts
  readable, and a system of 30 parts with two voices each on one page.

## Open

- Tempo and sound as user settings, once tempo marks are read.

## Voice sheets

One PDF per voice, for every singer or player, downloaded together in a ZIP
(`GET /api/v1/jobs/{id}/voice-sheets`, one sheet to look at under `.../voice-sheets/{part_id}`).

- A sheet holds one part. Two voices of a shared staff get one sheet if the user asks.
- Every sheet gets what concerns all players: repeat signs, endings, jumps, rehearsal letters and the
  tempo words above the top part. Words that are not tempo words stay with their own part.
- Rest bars in a row are printed as one bar with their number. A bar with a sign of its own (ending,
  Fine, To Coda, D.C., D.S.) is never hidden in such a run.
- A page ends early where the players rest just before or after the turn, if that needs no extra page.
- Title, composer, voice name, bar numbers, words and dynamics are printed, all in black.

## Transposing

A download can be transposed; the stored score stays as the sheet has it.

- The whole piece moves up or down by at most six semitones, which reaches every key. Notes and
  key signatures move together. A key that would need more than six sharps or flats is written as
  its neighbour, notes and all.
- `GET /api/v1/jobs/{id}/transposition` names the key before and after and warns about every part
  that leaves the usual range of its voice or instrument, each voice of a shared part against its
  own range. Unknown voices are not checked, nor instruments whose transposition is unknown.
- MusicXML, MIDI, PDF, voice sheets and playback (so also the practice tracks) take `semitones`.
- One voice on a staff of its own, whose sound is known, can get an extra sheet for another instrument: it sounds the
  same, with that instrument's written notes and clef. Notes are not moved by octaves to suit it.
